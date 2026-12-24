//! Your TLS 1.3 implementation. Add more files as it grows.

// The starter code doesn't use everything yet. Remove this line once yours does.
#![allow(dead_code, unused_imports, unused_mut, unused_variables)]

use std::io::{self, Read, Write};
use std::net::TcpStream;

pub struct Config {
    pub cert_path: String,
    pub key_path: String,
}

/// Handles one connection from a client.
pub fn serve(mut tcp: TcpStream, config: &Config) -> io::Result<()> {
    // You can use print statements as follows for debugging, they'll be visible when running tests.
    eprintln!("Logs from your program will appear here!");

    // Uncomment the code below to pass the first stage
    // // Every record starts with 5 bytes: the type, a version, and the length of what follows.
    // let mut header = [0; 5];
    // tcp.read_exact(&mut header)?;
    // let length = u16::from_be_bytes([header[3], header[4]]);
    // let mut body = vec![0; length as usize];
    // tcp.read_exact(&mut body)?;
    //
    // // An alert (21) with two bytes: it's fatal (2), and the reason is the protocol version (70).
    // tcp.write_all(&[21, 0x03, 0x03, 0, 2, 2, 70])?;

    Ok(())
}
