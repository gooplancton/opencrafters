use std::env;
use std::fs;
use std::process;

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        eprintln!("Usage: {} <command> <file>...", args[0]);
        process::exit(1);
    }

    // You can use print statements as follows for debugging, they'll be visible when running tests.
    eprintln!("Logs from your program will appear here!");

    match args[1].as_str() {
        "header" => {
            // Uncomment the code below to pass the first stage
            // let data = fs::read(&args[2]).expect("could not read the capture file");
            // if data.len() < 24 {
            //     eprintln!("the file is too short to be a pcap capture");
            //     process::exit(1);
            // }
            //
            // // The magic number tells us which byte order the rest of the file uses.
            // let little_endian = match data[0..4] {
            //     [0xd4, 0xc3, 0xb2, 0xa1] => true,
            //     [0xa1, 0xb2, 0xc3, 0xd4] => false,
            //     _ => {
            //         eprintln!("not a pcap file");
            //         process::exit(1);
            //     }
            // };
            // let u16_at = |i: usize| {
            //     let bytes = [data[i], data[i + 1]];
            //     if little_endian { u16::from_le_bytes(bytes) } else { u16::from_be_bytes(bytes) }
            // };
            // let u32_at = |i: usize| {
            //     let bytes = [data[i], data[i + 1], data[i + 2], data[i + 3]];
            //     if little_endian { u32::from_le_bytes(bytes) } else { u32::from_be_bytes(bytes) }
            // };
            //
            // println!("byte order: {}", if little_endian { "little-endian" } else { "big-endian" });
            // println!("version: {}.{}", u16_at(4), u16_at(6));
            // println!("snaplen: {}", u32_at(16));
            // println!("link type: {}", u32_at(20));
        }
        command => {
            eprintln!("Unknown command: {command}");
            process::exit(1);
        }
    }
}
