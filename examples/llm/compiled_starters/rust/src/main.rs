use std::env;
use std::path::Path;
use std::process;

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        eprintln!("Usage: ./your_program.sh <command> <model directory> ...");
        process::exit(1);
    }
    let directory = Path::new(&args[2]);

    // You can use print statements as follows for debugging, they'll be visible when running tests.
    eprintln!("Logs from your program will appear here!");

    match args[1].as_str() {
        "tensors" => {
            let path = directory.join("model.safetensors");
            // Uncomment the code below to pass the first stage
            // let data = std::fs::read(&path).expect("could not read the model");
            // // The file starts with the size of the header, as a 64-bit little-endian number.
            // let size = u64::from_le_bytes(data[..8].try_into().unwrap()) as usize;
            // let header: serde_json::Map<String, serde_json::Value> =
            //     serde_json::from_slice(&data[8..8 + size]).expect("the header isn't valid JSON");
            //
            // // serde_json keeps the names in alphabetical order.
            // for (name, tensor) in &header {
            //     if name != "__metadata__" {
            //         let shape = tensor["shape"].as_array().unwrap();
            //         let shape: Vec<String> = shape.iter().map(|n| n.to_string()).collect();
            //         println!("{name} {} {}", tensor["dtype"].as_str().unwrap(), shape.join("x"));
            //     }
            // }
        }
        command => {
            eprintln!("Unknown command: {command}");
            process::exit(1);
        }
    }
}
