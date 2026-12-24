//! A small HTTP/1.1 server. You don't need to change this file.
//!
//! It doesn't know what it's talking to: anything that implements `Read` and
//! `Write` will do. That can be a TCP connection or, later, a TLS connection.

use std::io::{self, Read, Write};

/// Answers requests until the client leaves or asks to close the connection.
pub fn serve<S: Read + Write>(stream: &mut S) -> io::Result<()> {
    let mut buffer = Vec::new(); // bytes we have received but not handled yet
    loop {
        // The head of a request ends with an empty line.
        let head_end = loop {
            if let Some(index) = buffer.windows(4).position(|window| window == b"\r\n\r\n") {
                break index + 4;
            }
            if !receive(stream, &mut buffer)? {
                return Ok(());
            }
        };
        let head = String::from_utf8_lossy(&buffer[..head_end]).to_string();
        let header = |name: &str| {
            head.lines().skip(1).find_map(|line| {
                let (key, value) = line.split_once(':')?;
                key.eq_ignore_ascii_case(name).then(|| value.trim().to_string())
            })
        };

        let length: usize = header("content-length").and_then(|value| value.parse().ok()).unwrap_or(0);
        while buffer.len() < head_end + length {
            if !receive(stream, &mut buffer)? {
                return Ok(());
            }
        }
        let body = buffer[head_end..head_end + length].to_vec();
        buffer.drain(..head_end + length);

        let mut request_line = head.lines().next().unwrap_or("").split(' ');
        let method = request_line.next().unwrap_or("");
        let path = request_line.next().unwrap_or("");
        let close = header("connection").is_some_and(|value| value.eq_ignore_ascii_case("close"));

        let (status, body) = respond(method, path, body);
        let connection = if close { "close" } else { "keep-alive" };
        let mut response = format!(
            "HTTP/1.1 {status}\r\nContent-Type: text/plain\r\nContent-Length: {}\r\nConnection: {connection}\r\n\r\n",
            body.len()
        )
        .into_bytes();
        response.extend(body);
        stream.write_all(&response)?;
        stream.flush()?;
        if close {
            return Ok(());
        }
    }
}

fn respond(method: &str, path: &str, body: Vec<u8>) -> (&'static str, Vec<u8>) {
    if method == "POST" && path == "/echo" {
        return ("200 OK", body);
    }
    if method == "GET" && path == "/" {
        return ("200 OK", b"Hello, world!\n".to_vec());
    }
    if let ("GET", Some(text)) = (method, path.strip_prefix("/echo/")) {
        return ("200 OK", text.as_bytes().to_vec());
    }
    if let ("GET", Some(Ok(count))) = (method, path.strip_prefix("/bytes/").map(|n| n.parse::<usize>())) {
        if count <= 9_999_999 {
            return ("200 OK", (0..count).map(|i| (i * 31 + (i >> 8)) as u8).collect());
        }
    }
    ("404 Not Found", b"Not found\n".to_vec())
}

/// Adds the next bytes to the buffer. Returns false at the end of the stream.
fn receive<S: Read>(stream: &mut S, buffer: &mut Vec<u8>) -> io::Result<bool> {
    let mut chunk = [0; 16384];
    let count = stream.read(&mut chunk)?;
    buffer.extend_from_slice(&chunk[..count]);
    Ok(count > 0)
}
