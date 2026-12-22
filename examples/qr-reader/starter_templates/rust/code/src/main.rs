use std::env;
use std::process;

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        eprintln!("Usage: {} <command> <image.pgm>", args[0]);
        process::exit(1);
    }

    // You can use print statements as follows for debugging, they'll be visible when running tests.
    eprintln!("Logs from your program will appear here!");

    match args[1].as_str() {
        "info" => {
            // Uncomment the code below to pass the first stage
            // let data = std::fs::read(&args[2]).expect("could not read the image");
            // if !data.starts_with(b"P5") {
            //     eprintln!("not a binary PGM image");
            //     process::exit(1);
            // }
            //
            // // The header has three numbers: width, height and the brightest possible value.
            // let mut numbers = Vec::new();
            // let mut pos = 2;
            // while numbers.len() < 3 {
            //     while data[pos].is_ascii_whitespace() {
            //         pos += 1;
            //     }
            //     if data[pos] == b'#' {
            //         // A comment: skip the rest of the line
            //         while data[pos] != b'\n' {
            //             pos += 1;
            //         }
            //         continue;
            //     }
            //     let mut number = 0;
            //     while data[pos].is_ascii_digit() {
            //         number = number * 10 + (data[pos] - b'0') as usize;
            //         pos += 1;
            //     }
            //     numbers.push(number);
            // }
            // let (width, height) = (numbers[0], numbers[1]);
            //
            // // Exactly one whitespace character separates the header from the pixels.
            // let pixels = &data[pos + 1..pos + 1 + width * height];
            //
            // println!("size: {width}x{height}");
            // println!("darkest: {}", pixels.iter().min().unwrap());
            // println!("brightest: {}", pixels.iter().max().unwrap());
        }
        command => {
            eprintln!("Unknown command: {command}");
            process::exit(1);
        }
    }
}
