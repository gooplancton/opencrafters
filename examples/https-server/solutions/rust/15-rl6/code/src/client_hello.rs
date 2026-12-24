use std::collections::HashMap;

use crate::error::{Error, DECODE_ERROR, HANDSHAKE_FAILURE, PROTOCOL_VERSION, UNEXPECTED_MESSAGE};

pub const TLS_1_3: u16 = 0x0304;
pub const TLS_AES_128_GCM_SHA256: u16 = 0x1301;
pub const X25519: u16 = 0x001d;
pub const ALPN: u16 = 16;
pub const SUPPORTED_VERSIONS: u16 = 43;
pub const KEY_SHARE: u16 = 51;

/// Reads fields from a message, and never reads past its end.
struct Reader<'a>(&'a [u8]);

impl<'a> Reader<'a> {
    fn bytes(&mut self, length: usize) -> Result<&'a [u8], Error> {
        if length > self.0.len() {
            return Err(Error::Alert(DECODE_ERROR));
        }
        let (bytes, rest) = self.0.split_at(length);
        self.0 = rest;
        Ok(bytes)
    }

    /// A big-endian number with `size` bytes.
    fn number(&mut self, size: usize) -> Result<usize, Error> {
        Ok(self.bytes(size)?.iter().fold(0, |number, &byte| number << 8 | byte as usize))
    }

    /// A list with its length in front, which takes up `size` bytes.
    fn list(&mut self, size: usize) -> Result<Reader<'a>, Error> {
        let length = self.number(size)?;
        Ok(Reader(self.bytes(length)?))
    }

    fn contains(mut self, wanted: u16) -> Result<bool, Error> {
        let mut found = false;
        while !self.0.is_empty() {
            found |= self.number(2)? == wanted as usize;
        }
        Ok(found)
    }
}

pub struct ClientHello {
    pub random: Vec<u8>,
    pub session_id: Vec<u8>,
    pub public_key: [u8; 32],
    /// The protocols the client wants to speak on top of TLS, if it says so.
    pub protocols: Option<Vec<Vec<u8>>>,
}

pub fn parse(message: &[u8]) -> Result<ClientHello, Error> {
    let mut reader = Reader(message);
    if reader.number(1)? != 1 {
        return Err(Error::Alert(UNEXPECTED_MESSAGE));
    }
    let mut hello = reader.list(3)?;
    hello.number(2)?; // legacy version
    let random = hello.bytes(32)?.to_vec();
    let session_id = hello.list(1)?.0.to_vec();
    let cipher_suites = hello.list(2)?;
    hello.list(1)?; // compression methods

    let mut extensions = HashMap::new();
    if !hello.0.is_empty() {
        let mut list = hello.list(2)?;
        while !list.0.is_empty() {
            extensions.insert(list.number(2)? as u16, list.list(2)?.0);
        }
    }
    let extension = |number: u16| extensions.get(&number).map(|data| Reader(data));

    let tls_1_3 = match extension(SUPPORTED_VERSIONS) {
        Some(mut versions) => versions.list(1)?.contains(TLS_1_3)?,
        None => false,
    };
    if !tls_1_3 {
        return Err(Error::Alert(PROTOCOL_VERSION));
    }
    if !cipher_suites.contains(TLS_AES_128_GCM_SHA256)? {
        return Err(Error::Alert(HANDSHAKE_FAILURE));
    }

    let mut public_key = None;
    if let Some(mut data) = extension(KEY_SHARE) {
        let mut shares = data.list(2)?;
        while !shares.0.is_empty() {
            let group = shares.number(2)?;
            let key = shares.list(2)?.0;
            if group == X25519 as usize {
                public_key = key.try_into().ok();
            }
        }
    }

    let mut protocols = None;
    if let Some(mut data) = extension(ALPN) {
        let mut list = data.list(2)?;
        let mut names = Vec::new();
        while !list.0.is_empty() {
            names.push(list.list(1)?.0.to_vec());
        }
        protocols = Some(names);
    }

    let public_key = public_key.ok_or(Error::Alert(HANDSHAKE_FAILURE))?;
    Ok(ClientHello { random, session_id, public_key, protocols })
}
