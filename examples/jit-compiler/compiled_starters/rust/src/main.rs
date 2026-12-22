use std::env;
use std::fs;
use std::process;

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        eprintln!("Usage: {} run <program> [args...]", args[0]);
        process::exit(2);
    }

    // You can use print statements as follows for debugging, they'll be visible when running tests.
    eprintln!("Logs from your program will appear here!");

    let source = fs::read_to_string(&args[2]).expect("could not read the program");

    match args[1].as_str() {
        "run" => {
            eprintln!("Running a program of {} lines", source.lines().count());

            // Uncomment the code below to pass the first stage
            // let register = |word: &str| -> usize { word[1..].parse().expect("expected a register") };
            // let mut registers = [0i64; 16];
            // for line in source.lines() {
            //     let code = line.split(';').next().unwrap().replace(',', " ");
            //     let words: Vec<&str> = code.split_whitespace().collect();
            //     match words.as_slice() {
            //         [] | ["func", _] => {}
            //         ["const", d, value] => registers[register(d)] = value.parse().expect("expected a constant"),
            //         ["ret", a] => {
            //             println!("{}", registers[register(a)]);
            //             return;
            //         }
            //         _ => panic!("unknown instruction: {line}"),
            //     }
            // }
        }
        command => {
            eprintln!("Unknown command: {command}");
            process::exit(2);
        }
    }
}
