//! Reference solution for every stage of "Build your own QR code reader".

mod content;
mod geometry;
mod image;
mod locate;
mod reed_solomon;
mod symbol;

use std::env;
use std::io::{self, Write};
use std::process;

use image::{Bitmap, Image};
use locate::Candidate;
use symbol::Grid;

type Result<T> = std::result::Result<T, String>;

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        eprintln!("Usage: {} <command> <image.pgm>", args[0]);
        process::exit(1);
    }
    if let Err(message) = run(&args[1], &args[2]) {
        eprintln!("{message}");
        process::exit(1);
    }
}

fn run(command: &str, path: &str) -> Result<()> {
    let image = Image::read(path)?;
    match command {
        "info" => {
            let (darkest, brightest) = image.range();
            println!("size: {}x{}", image.width, image.height);
            println!("darkest: {darkest}");
            println!("brightest: {brightest}");
        }
        "bounds" => print_bounds(&image.threshold())?,
        "finders" => {
            let best = best_candidate(&image)?;
            for (name, p) in ["top left", "top right", "bottom left"].iter().zip(best.finders) {
                println!("{name}: {:.0},{:.0}", p.x, p.y);
            }
        }
        "decode" => {
            let mut text = decode(&image)?;
            text.push(b'\n');
            io::stdout().write_all(&text).map_err(|e| e.to_string())?;
        }
        _ => inspect(command, &best_candidate(&image)?.grid)?,
    }
    Ok(())
}

/// The commands that look inside a symbol that was already found.
fn inspect(command: &str, grid: &Grid) -> Result<()> {
    match command {
        "modules" => print!("{}", grid.to_text()),
        "format" => {
            let format = grid.format()?;
            println!("version: {}", grid.version());
            println!("error correction: {}", format.level);
            println!("mask: {}", format.mask);
        }
        "unmask" => print!("{}", grid.unmasked(grid.format()?.mask).to_text()),
        "codewords" => {
            for line in grid.codewords(grid.format()?.mask).chunks(16) {
                println!("{}", hex(line));
            }
        }
        "syndromes" => {
            for (i, block) in grid.blocks(&grid.format()?).iter().enumerate() {
                println!("block {}: {}", i + 1, hex(&reed_solomon::syndromes(&block.codewords, block.ec_len)));
            }
        }
        "errors" => {
            for (i, block) in grid.blocks(&grid.format()?).iter().enumerate() {
                let errors = reed_solomon::find_errors(&block.codewords, block.ec_len)?;
                let positions: Vec<String> = errors.iter().map(|e| e.position.to_string()).collect();
                println!("block {}: {}", i + 1, if positions.is_empty() { "none".into() } else { positions.join(" ") });
            }
        }
        _ => return Err(format!("Unknown command: {command}")),
    }
    Ok(())
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect::<Vec<_>>().join(" ")
}

fn print_bounds(bitmap: &Bitmap) -> Result<()> {
    let (mut left, mut top, mut right, mut bottom, mut count) = (usize::MAX, usize::MAX, 0, 0, 0);
    for y in 0..bitmap.height {
        for x in 0..bitmap.width {
            if bitmap.dark(x, y) {
                left = left.min(x);
                right = right.max(x);
                top = top.min(y);
                bottom = bottom.max(y);
                count += 1;
            }
        }
    }
    if count == 0 {
        return Err("the image is blank".into());
    }
    println!("dark pixels: {count}");
    println!("symbol: {}x{} at {left},{top}", right - left + 1, bottom - top + 1);
    Ok(())
}

/// Possible symbols, best first. A single threshold works for flat scans; photos may need a local one.
/// Always try both: the fixed patterns can look perfect when the corner without any is too dark.
fn candidates(image: &Image) -> Vec<Candidate> {
    let mut found = locate::find_symbols(&image.threshold());
    found.extend(locate::find_symbols(&image.smooth().local_threshold()));
    found.sort_by(|a, b| b.quality.total_cmp(&a.quality));
    found
}

fn best_candidate(image: &Image) -> Result<Candidate> {
    candidates(image).into_iter().next().ok_or_else(|| "no QR code found".into())
}

fn decode(image: &Image) -> Result<Vec<u8>> {
    let mut result = Err("no QR code found".into());
    for candidate in candidates(image) {
        result = decode_grid(&candidate.grid);
        if result.is_ok() {
            break;
        }
    }
    result
}

fn decode_grid(grid: &Grid) -> Result<Vec<u8>> {
    let mut data = Vec::new();
    for mut block in grid.blocks(&grid.format()?) {
        reed_solomon::correct(&mut block.codewords, block.ec_len)?;
        data.extend(&block.codewords[..block.codewords.len() - block.ec_len]);
    }
    content::decode(&data, grid.version())
}
