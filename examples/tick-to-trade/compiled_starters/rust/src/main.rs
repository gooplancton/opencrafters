use std::collections::HashMap;
use std::io::Write;
use std::net::TcpStream;
use std::process;

/// Parses `<command> --name value --name value ...`. Ignore options you don't
/// use yet: later stages add more of them.
fn parse_args() -> (String, HashMap<String, String>) {
    let mut args = std::env::args().skip(1);
    let command = args.next().unwrap_or_default();
    let mut options = HashMap::new();
    while let (Some(name), Some(value)) = (args.next(), args.next()) {
        options.insert(name.trim_start_matches("--").to_string(), value);
    }
    (command, options)
}

fn main() {
    let (command, options) = parse_args();

    // You can use print statements as follows for debugging, they'll be visible when running tests.
    eprintln!("Logs from your program will appear here!");

    match command.as_str() {
        "trade" => {
            // Uncomment the code below to pass the first stage
            // let port = &options["oe-port"];
            // let mut exchange = TcpStream::connect(format!("127.0.0.1:{port}")).expect("couldn't connect to the exchange");
            //
            // // Logon: 'L' followed by the account, padded with spaces to 16 bytes.
            // let logon = format!("L{:<16}", options["account"]);
            // exchange.write_all(logon.as_bytes()).expect("couldn't send the logon message");
            //
            // // Stay connected: the tester stops the program when it's done.
            // loop {
            //     std::thread::park();
            // }
        }
        other => {
            eprintln!("Unknown command: {other}");
            process::exit(1);
        }
    }
}
