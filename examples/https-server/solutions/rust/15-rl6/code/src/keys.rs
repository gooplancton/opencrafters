//! The key schedule: turns one shared secret into all the keys of a connection.

use aes_gcm::aead::{Aead, KeyInit, Payload};
use aes_gcm::Aes128Gcm;
use hkdf::Hkdf;
use hmac::{Hmac, Mac};
use sha2::{Digest, Sha256};

use crate::error::{Error, BAD_RECORD_MAC};

pub type Secret = [u8; 32];

pub fn sha256(data: &[u8]) -> Secret {
    Sha256::digest(data).into()
}

fn extract(salt: &[u8], input: &[u8]) -> Secret {
    Hkdf::<Sha256>::extract(Some(salt), input).0.into()
}

/// HKDF-Expand-Label from RFC 8446, section 7.1.
pub fn expand_label(secret: &[u8], label: &str, context: &[u8], length: usize) -> Vec<u8> {
    let mut info = (length as u16).to_be_bytes().to_vec();
    info.push(6 + label.len() as u8);
    info.extend(b"tls13 ");
    info.extend(label.as_bytes());
    info.push(context.len() as u8);
    info.extend(context);
    let mut output = vec![0; length];
    let hkdf = Hkdf::<Sha256>::from_prk(secret).expect("the secret is too short");
    hkdf.expand(&info, &mut output).expect("the length is too large");
    output
}

/// A new secret, as long as a hash.
pub fn derive_secret(secret: &[u8], label: &str, transcript_hash: &Secret) -> Secret {
    expand_label(secret, label, transcript_hash, 32).try_into().unwrap()
}

pub fn handshake_secret(shared_secret: &[u8]) -> Secret {
    let early = extract(&[0; 32], &[0; 32]); // there's no pre-shared key
    extract(&derive_secret(&early, "derived", &sha256(b"")), shared_secret)
}

pub fn master_secret(handshake_secret: &Secret) -> Secret {
    extract(&derive_secret(handshake_secret, "derived", &sha256(b"")), &[0; 32])
}

/// The HMAC that a Finished message holds.
pub fn finished_mac(traffic_secret: &Secret, transcript_hash: &Secret) -> Hmac<Sha256> {
    let key = expand_label(traffic_secret, "finished", b"", 32);
    <Hmac<Sha256> as Mac>::new_from_slice(&key).unwrap().chain_update(transcript_hash)
}

/// Encrypts or decrypts the records of one direction.
pub struct RecordCipher {
    aead: Aes128Gcm,
    iv: [u8; 12],
    sequence_number: u64,
}

impl RecordCipher {
    pub fn new(traffic_secret: &Secret) -> Self {
        let key = expand_label(traffic_secret, "key", b"", 16);
        let iv = expand_label(traffic_secret, "iv", b"", 12);
        RecordCipher { aead: Aes128Gcm::new_from_slice(&key).unwrap(), iv: iv.try_into().unwrap(), sequence_number: 0 }
    }

    fn next_nonce(&mut self) -> [u8; 12] {
        let mut nonce = self.iv;
        for (byte, number) in nonce[4..].iter_mut().zip(self.sequence_number.to_be_bytes()) {
            *byte ^= number;
        }
        self.sequence_number += 1;
        nonce
    }

    pub fn encrypt(&mut self, plaintext: &[u8], header: &[u8]) -> Vec<u8> {
        let nonce = self.next_nonce();
        self.aead.encrypt(&nonce.into(), Payload { msg: plaintext, aad: header }).expect("could not encrypt")
    }

    pub fn decrypt(&mut self, body: &[u8], header: &[u8]) -> Result<Vec<u8>, Error> {
        let nonce = self.next_nonce();
        self.aead
            .decrypt(&nonce.into(), Payload { msg: body, aad: header })
            .map_err(|_| Error::Alert(BAD_RECORD_MAC))
    }
}
