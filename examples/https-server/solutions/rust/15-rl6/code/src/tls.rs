//! A TLS 1.3 server with one cipher suite (TLS_AES_128_GCM_SHA256), one key
//! exchange (X25519) and one signature algorithm (ECDSA with P-256).

use std::env;
use std::fs::{self, OpenOptions};
use std::io::{self, Read, Write};
use std::net::TcpStream;

use hmac::Mac;
use p256::ecdsa::signature::Signer;
use p256::ecdsa::{DerSignature, SigningKey};
use p256::pkcs8::DecodePrivateKey;
use rand_core::{OsRng, RngCore};
use x25519_dalek::{EphemeralSecret, PublicKey};

use crate::client_hello::{self, ALPN, KEY_SHARE, SUPPORTED_VERSIONS, TLS_1_3, TLS_AES_128_GCM_SHA256, X25519};
use crate::error::*;
use crate::http;
use crate::keys::{derive_secret, finished_mac, handshake_secret, master_secret, sha256, RecordCipher, Secret};

pub struct Config {
    pub cert_path: String,
    pub key_path: String,
}

// Record types
const CHANGE_CIPHER_SPEC: u8 = 20;
const ALERT: u8 = 21;
const HANDSHAKE: u8 = 22;
const APPLICATION_DATA: u8 = 23;

// Handshake messages
const SERVER_HELLO: u8 = 2;
const ENCRYPTED_EXTENSIONS: u8 = 8;
const CERTIFICATE: u8 = 11;
const CERTIFICATE_VERIFY: u8 = 15;
const FINISHED: u8 = 20;

const ECDSA_SECP256R1_SHA256: u16 = 0x0403;
const MAX_CONTENT: usize = 16384;

/// Handles one connection from a client.
pub fn serve(tcp: TcpStream, config: &Config) -> io::Result<()> {
    let mut tls = TlsStream { tcp, read_cipher: None, write_cipher: None, transcript: Vec::new(), received: Vec::new(), alert: None };
    match tls.handshake(config) {
        Ok(()) => {}
        Err(Error::Alert(alert)) => return tls.send_alert(alert),
        Err(Error::Io(error)) => return Err(error),
    }
    let result = http::serve(&mut tls);
    match tls.alert {
        Some(alert) => tls.send_alert(alert),
        None => result.and_then(|()| tls.send_alert(CLOSE_NOTIFY)),
    }
}

struct TlsStream {
    tcp: TcpStream,
    read_cipher: Option<RecordCipher>,
    write_cipher: Option<RecordCipher>,
    transcript: Vec<u8>,
    /// Application data that was decrypted but not read yet.
    received: Vec<u8>,
    /// The alert to send because of an error in `read`, which can only return an `io::Error`.
    alert: Option<u8>,
}

impl TlsStream {
    fn handshake(&mut self, config: &Config) -> Result<(), Error> {
        let (kind, message) = self.read_record()?;
        if kind != HANDSHAKE {
            return Err(Error::Alert(UNEXPECTED_MESSAGE));
        }
        let hello = client_hello::parse(&message)?;
        self.transcript.extend(message);

        // Without a protocol in common there's no point in going on.
        let protocol = b"http/1.1";
        if hello.protocols.as_ref().is_some_and(|names| !names.iter().any(|name| name == protocol)) {
            return Err(Error::Alert(NO_APPLICATION_PROTOCOL));
        }

        // Key exchange
        let private_key = EphemeralSecret::random_from_rng(OsRng);
        let public_key = PublicKey::from(&private_key);
        let shared_secret = private_key.diffie_hellman(&PublicKey::from(hello.public_key));
        let mut random = [0; 32];
        OsRng.fill_bytes(&mut random);
        let key_share = [&X25519.to_be_bytes()[..], &list(2, public_key.as_bytes())].concat();
        let extensions = [extension(SUPPORTED_VERSIONS, &TLS_1_3.to_be_bytes()), extension(KEY_SHARE, &key_share)].concat();
        let body = [
            &[0x03, 0x03][..],
            &random,
            &list(1, &hello.session_id),
            &TLS_AES_128_GCM_SHA256.to_be_bytes(),
            &[0], // no compression
            &list(2, &extensions),
        ];
        self.send_message(SERVER_HELLO, &body.concat())?;

        // From here on, everything is encrypted.
        let secret = handshake_secret(shared_secret.as_bytes());
        let hash = self.transcript_hash();
        let client_secret = derive_secret(&secret, "c hs traffic", &hash);
        let server_secret = derive_secret(&secret, "s hs traffic", &hash);
        log_secret("CLIENT_HANDSHAKE_TRAFFIC_SECRET", &hello.random, &client_secret)?;
        log_secret("SERVER_HANDSHAKE_TRAFFIC_SECRET", &hello.random, &server_secret)?;
        self.read_cipher = Some(RecordCipher::new(&client_secret));
        self.write_cipher = Some(RecordCipher::new(&server_secret));

        let alpn = match hello.protocols {
            Some(_) => extension(ALPN, &list(2, &list(1, protocol))),
            None => Vec::new(),
        };
        self.send_message(ENCRYPTED_EXTENSIONS, &list(2, &alpn))?;

        let certificates = pem::parse_many(fs::read(&config.cert_path)?).map_err(io::Error::other)?;
        let entries: Vec<u8> = certificates.iter().flat_map(|cert| [list(3, cert.contents()), list(2, b"")].concat()).collect();
        self.send_message(CERTIFICATE, &[list(1, b""), list(3, &entries)].concat())?;

        let signed_content = [&[b' '; 64][..], b"TLS 1.3, server CertificateVerify\0", &self.transcript_hash()].concat();
        let key = SigningKey::from_pkcs8_pem(&fs::read_to_string(&config.key_path)?).map_err(io::Error::other)?;
        let signature: DerSignature = key.sign(&signed_content);
        let body = [&ECDSA_SECP256R1_SHA256.to_be_bytes()[..], &list(2, signature.as_bytes())].concat();
        self.send_message(CERTIFICATE_VERIFY, &body)?;

        let verify_data = finished_mac(&server_secret, &self.transcript_hash()).finalize().into_bytes();
        self.send_message(FINISHED, &verify_data)?;

        // The server switches to the application keys right after its Finished.
        let master = master_secret(&secret);
        let hash = self.transcript_hash();
        let client_app_secret = derive_secret(&master, "c ap traffic", &hash);
        let server_app_secret = derive_secret(&master, "s ap traffic", &hash);
        log_secret("CLIENT_TRAFFIC_SECRET_0", &hello.random, &client_app_secret)?;
        log_secret("SERVER_TRAFFIC_SECRET_0", &hello.random, &server_app_secret)?;
        self.write_cipher = Some(RecordCipher::new(&server_app_secret));

        // The client switches after its own.
        let (kind, message) = self.read_record()?;
        match kind {
            HANDSHAKE => {}
            ALERT => return Err(alert_from_client(&message).into()),
            _ => return Err(Error::Alert(UNEXPECTED_MESSAGE)),
        }
        let Some(verify_data) = message.strip_prefix(&[FINISHED, 0, 0, 32]) else {
            return Err(Error::Alert(UNEXPECTED_MESSAGE));
        };
        // This compares in constant time.
        finished_mac(&client_secret, &hash).verify_slice(verify_data).map_err(|_| Error::Alert(DECRYPT_ERROR))?;
        self.read_cipher = Some(RecordCipher::new(&client_app_secret));
        Ok(())
    }

    fn transcript_hash(&self) -> Secret {
        sha256(&self.transcript)
    }

    fn send_message(&mut self, kind: u8, body: &[u8]) -> io::Result<()> {
        let message = [&[kind][..], &list(3, body)].concat();
        self.transcript.extend(&message);
        self.write_records(HANDSHAKE, &message)
    }

    /// Returns the type and the content of the next record.
    fn read_record(&mut self) -> Result<(u8, Vec<u8>), Error> {
        loop {
            let mut header = [0; 5];
            self.tcp.read_exact(&mut header)?;
            let length = u16::from_be_bytes([header[3], header[4]]) as usize;
            if length > MAX_CONTENT + 256 {
                return Err(Error::Alert(RECORD_OVERFLOW));
            }
            let mut body = vec![0; length];
            self.tcp.read_exact(&mut body)?;
            if header[0] == CHANGE_CIPHER_SPEC {
                // Some clients send this for the sake of old network equipment. It means nothing.
                continue;
            }
            let Some(cipher) = &mut self.read_cipher else {
                return Ok((header[0], body));
            };
            if header[0] != APPLICATION_DATA {
                return Err(Error::Alert(UNEXPECTED_MESSAGE));
            }

            // The content is followed by its type, and then any number of zeros.
            let mut content = cipher.decrypt(&body, &header)?;
            while content.last() == Some(&0) {
                content.pop();
            }
            let kind = content.pop().ok_or(Error::Alert(UNEXPECTED_MESSAGE))?;
            return Ok((kind, content));
        }
    }

    fn write_records(&mut self, kind: u8, data: &[u8]) -> io::Result<()> {
        for content in data.chunks(MAX_CONTENT) {
            let record = match &mut self.write_cipher {
                Some(cipher) => {
                    let plaintext = [content, &[kind]].concat();
                    let header = record_header(APPLICATION_DATA, plaintext.len() + 16);
                    [&header[..], &cipher.encrypt(&plaintext, &header)].concat()
                }
                None => [&record_header(kind, content.len())[..], content].concat(),
            };
            self.tcp.write_all(&record)?;
        }
        Ok(())
    }

    fn send_alert(&mut self, alert: u8) -> io::Result<()> {
        let level = if alert == CLOSE_NOTIFY { 1 } else { 2 };
        self.write_records(ALERT, &[level, alert])
    }
}

impl Read for TlsStream {
    fn read(&mut self, buffer: &mut [u8]) -> io::Result<usize> {
        // Returning 0 would mean the end of the stream, so skip empty records.
        while self.received.is_empty() {
            match self.read_record() {
                Ok((APPLICATION_DATA, content)) => self.received = content,
                Ok((ALERT, content)) if content.get(1) == Some(&CLOSE_NOTIFY) => return Ok(0),
                Ok((ALERT, content)) => return Err(alert_from_client(&content)),
                Ok(_) => {
                    self.alert = Some(UNEXPECTED_MESSAGE);
                    return Err(io::Error::other("unexpected message"));
                }
                Err(Error::Alert(alert)) => {
                    self.alert = Some(alert);
                    return Err(io::Error::other("bad record"));
                }
                Err(Error::Io(error)) => return Err(error),
            }
        }
        let count = buffer.len().min(self.received.len());
        buffer[..count].copy_from_slice(&self.received[..count]);
        self.received.drain(..count);
        Ok(count)
    }
}

impl Write for TlsStream {
    fn write(&mut self, data: &[u8]) -> io::Result<usize> {
        self.write_records(APPLICATION_DATA, data)?;
        Ok(data.len())
    }

    fn flush(&mut self) -> io::Result<()> {
        self.tcp.flush()
    }
}

fn alert_from_client(content: &[u8]) -> io::Error {
    io::Error::other(format!("the client sent the alert {}", content.get(1).unwrap_or(&0)))
}

/// The data with its length in front, in `size` bytes.
fn list(size: usize, data: &[u8]) -> Vec<u8> {
    [&(data.len() as u32).to_be_bytes()[4 - size..], data].concat()
}

fn extension(number: u16, data: &[u8]) -> Vec<u8> {
    [&number.to_be_bytes()[..], &list(2, data)].concat()
}

fn record_header(kind: u8, length: usize) -> [u8; 5] {
    let [high, low] = (length as u16).to_be_bytes();
    [kind, 0x03, 0x03, high, low]
}

/// Wireshark and other tools can decrypt the connection with this file.
fn log_secret(label: &str, client_random: &[u8], secret: &Secret) -> io::Result<()> {
    let Ok(path) = env::var("SSLKEYLOGFILE") else { return Ok(()) };
    let line = format!("{label} {} {}\n", hex(client_random), hex(secret));
    OpenOptions::new().create(true).append(true).open(path)?.write_all(line.as_bytes())
}

pub fn hex(data: &[u8]) -> String {
    data.iter().map(|byte| format!("{byte:02x}")).collect()
}
