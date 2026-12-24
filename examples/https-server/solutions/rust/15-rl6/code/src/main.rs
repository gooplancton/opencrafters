mod client_hello;
mod error;
mod http;
mod keys;
mod tls;

use std::env;
use std::io::{self, ErrorKind};
use std::net::{TcpListener, TcpStream};
use std::process;
use std::sync::Arc;
use std::thread;

fn main() {
    let args: Vec<String> = env::args().skip(1).collect();

    if args.first().is_some_and(|command| command == "expand-label") {
        let output = keys::expand_label(&unhex(&args[1]), &args[2], &unhex(&args[3]), args[4].parse().unwrap());
        println!("{}", tls::hex(&output));
        return;
    }

    let port: u16 = match option(&args, "--port").map(|port| port.parse()) {
        Some(Ok(port)) => port,
        _ => {
            eprintln!("Usage: ./your_program.sh --port <port> [--cert <cert.pem> --key <key.pem>]");
            process::exit(1);
        }
    };

    // With a certificate this is an HTTPS server, without one it's a plain HTTP server.
    let config = match (option(&args, "--cert"), option(&args, "--key")) {
        (Some(cert_path), Some(key_path)) => Some(Arc::new(tls::Config { cert_path, key_path })),
        _ => None,
    };

    let listener = TcpListener::bind(("127.0.0.1", port)).expect("could not listen on the port");
    for tcp in listener.incoming() {
        let Ok(tcp) = tcp else { continue };
        let config = config.clone();
        // Every connection has its own thread, so a slow client doesn't block the others.
        thread::spawn(move || {
            if let Err(error) = handle_connection(tcp, config.as_deref()) {
                // Clients may disconnect at any time. That's not worth a message.
                if !matches!(error.kind(), ErrorKind::UnexpectedEof | ErrorKind::ConnectionReset | ErrorKind::BrokenPipe) {
                    eprintln!("Connection closed: {error}");
                }
            }
        });
    }
}

fn handle_connection(mut tcp: TcpStream, config: Option<&tls::Config>) -> io::Result<()> {
    tcp.set_nodelay(true)?;
    match config {
        Some(config) => tls::serve(tcp, config),
        None => http::serve(&mut tcp),
    }
}

/// Returns the value that follows an option like `--port`.
fn option(args: &[String], name: &str) -> Option<String> {
    let index = args.iter().position(|arg| arg == name)?;
    args.get(index + 1).cloned()
}

fn unhex(text: &str) -> Vec<u8> {
    (0..text.len()).step_by(2).map(|i| u8::from_str_radix(&text[i..i + 2], 16).expect("not a hexadecimal number")).collect()
}
