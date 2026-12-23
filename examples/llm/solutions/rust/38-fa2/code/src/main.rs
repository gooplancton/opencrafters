mod chat;
mod linear;
mod model;
mod sample;
mod speculate;
mod tokenizer;
mod watermark;
mod weights;

use std::io::Write;
use std::path::Path;
use std::process;

use model::{norm, Cache, Model};
use sample::{best, pick, probabilities};
use tokenizer::Tokenizer;
use weights::Weights;

pub fn join<T: ToString>(values: &[T]) -> String {
    values.iter().map(T::to_string).collect::<Vec<_>>().join(" ")
}

fn numbers(args: &[String]) -> Vec<u32> {
    args.iter().map(|a| a.parse().expect("expected a number")).collect()
}

fn write_line(bytes: &[u8]) {
    let mut out = std::io::stdout().lock();
    out.write_all(bytes).unwrap();
    out.write_all(b"\n").unwrap();
}

fn print_rows(x: &[f32], size: usize) {
    for row in x.chunks(size) {
        println!("{}", join(&row.iter().map(|v| format!("{v:.4}")).collect::<Vec<_>>()));
    }
}

/// Writes a text after the prompt. `choose` gets the text so far and the logits.
fn generate(model: &Model, tokenizer: &Tokenizer, count: usize, prompt: &str, choose: impl Fn(&[u32], &[f32]) -> u32) {
    let mut cache = Cache::new(model);
    let mut ids = vec![tokenizer.special.bos];
    ids.extend(tokenizer.encode(prompt));
    for _ in 0..count {
        if ids.len() > model.context {
            break;
        }
        let token = choose(&ids, &model.next(&ids[cache.length..], &mut cache));
        if tokenizer.stops(token) {
            break;
        }
        ids.push(token);
        std::io::stdout().write_all(&tokenizer.decode(&[token])).unwrap();
        std::io::stdout().flush().unwrap();
    }
    println!();
}

fn main() {
    let mut args: Vec<String> = std::env::args().skip(1).collect();
    let gpu = args.iter().any(|a| a == "--gpu");
    args.retain(|a| a != "--gpu");
    if args.len() < 2 {
        eprintln!("Usage: ./your_program.sh <command> <model directory> ...");
        process::exit(1);
    }
    let directory = Path::new(&args[1]);
    let rest = &args[2..];
    match args[0].as_str() {
        "tensors" => {
            for (name, t) in &Weights::open(directory).tensors {
                println!("{name} {} {}", t.dtype, join(&t.shape).replace(' ', "x"));
            }
        }
        "row" => {
            let weights = Weights::open(directory);
            let columns = weights.shape(&rest[0]).1;
            let row = weights.floats(&rest[0]).chunks(columns).nth(rest[1].parse().unwrap()).unwrap().to_vec();
            println!("{}", join(&row.iter().map(|v| format!("{v:.6}")).collect::<Vec<_>>()));
        }
        "decode" => write_line(&Tokenizer::open(directory).decode(&numbers(rest))),
        "merge" => println!("{}", join(&Tokenizer::open(directory).merge(rest[0].as_bytes()))),
        "encode" => println!("{}", join(&Tokenizer::open(directory).encode(&rest[0]))),
        "train-tokenizer" => {
            let text = std::fs::read_to_string(directory).expect("could not read the text");
            for (i, (a, b)) in tokenizer::train(&text, rest[0].parse().unwrap()).iter().enumerate() {
                println!("{} {a} {b}", 256 + i);
            }
        }
        "quantize" => weights::quantize(directory, Path::new(&rest[0])).expect("could not write the model"),
        "chat" => chat::chat(directory, rest[0].parse().unwrap(), gpu),
        command @ ("embed" | "query-heads" | "queries" | "attention" | "mlp" | "hidden" | "attention-weights") => {
            let model = Model::open(directory, gpu);
            let mut ids = numbers(rest);
            let shown = if command == "attention-weights" { ids.remove(0) as usize } else { 0 };
            let mut x = model.embed(&ids);
            if command == "embed" {
                return print_rows(&x, model.dim);
            }
            norm(&mut x, model.dim);
            let mut cache = Cache::new(&model);
            let n = ids.len();
            match command {
                "query-heads" => print_rows(&model.query_heads(&x, 0), model.dim),
                "queries" => print_rows(&model.queries(&x, 0, 0), model.dim),
                "attention" => print_rows(&model.attention(&x, 0, &mut cache, |_, _, _| {}), model.dim),
                "mlp" => print_rows(&model.mlp(&x, 0), model.dim),
                "hidden" => print_rows(&model.hidden(&ids, &mut cache), model.dim),
                _ => {
                    let print = |head: usize, _: usize, weights: &[f32]| {
                        if head == shown {
                            let mut row = weights.to_vec();
                            row.resize(n, 0.0);
                            print_rows(&row, n);
                        }
                    };
                    model.attention(&x, 0, &mut cache, print);
                }
            }
        }
        "next" => {
            let model = Model::open(directory, gpu);
            let logits = model.next(&numbers(rest), &mut Cache::new(&model));
            let p = probabilities(&logits, 1.0, 0);
            let mut order: Vec<usize> = (0..logits.len()).collect();
            order.sort_by(|a, b| logits[*b].total_cmp(&logits[*a]));
            for i in &order[..5] {
                println!("{i} {:.4} {:.4}", logits[*i], p[*i]);
            }
        }
        "sample" => {
            let model = Model::open(directory, gpu);
            let logits = model.next(&numbers(&rest[3..]), &mut Cache::new(&model));
            let p = probabilities(&logits, rest[0].parse().unwrap(), rest[1].parse().unwrap());
            for _ in 0..rest[2].parse().unwrap() {
                println!("{}", pick(&p));
            }
        }
        "generate" => {
            let (model, tokenizer) = (Model::open(directory, gpu), Tokenizer::open(directory));
            generate(&model, &tokenizer, rest[0].parse().unwrap(), &rest[1], |_, logits| best(logits));
        }
        "secret" => {
            let previous: Vec<u32> = rest[0].split(',').map(|v| v.parse().unwrap()).collect();
            let secrets = watermark::Secrets::new(args[1].parse().unwrap(), &previous);
            for token in numbers(&rest[1..]) {
                let u = secrets.of(token);
                println!("{u:.6} {}", if watermark::is_green(u) { "green" } else { "red" });
            }
        }
        "watermark" => {
            let (model, tokenizer) = (Model::open(directory, gpu), Tokenizer::open(directory));
            let (key, bonus) = (rest[0].parse().unwrap(), rest[1].parse().unwrap());
            let choose = |text: &[u32], logits: &[f32]| watermark::choose_green(key, bonus, text, logits);
            generate(&model, &tokenizer, rest[2].parse().unwrap(), &rest[3], choose);
        }
        "invisible" => {
            let (model, tokenizer) = (Model::open(directory, gpu), Tokenizer::open(directory));
            let (key, temperature, top_k) = (rest[0].parse().unwrap(), rest[1].parse().unwrap(), rest[2].parse().unwrap());
            let choose = |text: &[u32], logits: &[f32]| watermark::choose_invisible(key, &probabilities(logits, temperature, top_k), text);
            generate(&model, &tokenizer, rest[3].parse().unwrap(), &rest[4], choose);
        }
        "detect" => {
            let secrets = watermark::of_text(rest[0].parse().unwrap(), &Tokenizer::open(directory).encode(&rest[1]), 1);
            let (n, green) = (secrets.len() as f64, secrets.iter().filter(|u| watermark::is_green(**u)).count());
            println!("green: {green} of {n}\nz: {:.2}", (green as f64 - n / 2.0) / (n.sqrt() / 2.0));
        }
        "detect-invisible" => {
            let secrets = watermark::of_text(rest[0].parse().unwrap(), &Tokenizer::open(directory).encode(&rest[1]), 4);
            let (n, points) = (secrets.len() as f64, secrets.iter().map(|u| -(1.0 - u).ln()).sum::<f64>());
            println!("tokens: {n}\npoints: {points:.2}\nz: {:.2}", (points - n) / n.sqrt());
        }
        "loss" => {
            let (model, tokenizer) = (Model::open(directory, gpu), Tokenizer::open(directory));
            let mut ids = vec![tokenizer.special.bos];
            ids.extend(tokenizer.encode(&rest[0]));
            let logits = model.logits(&ids, &mut Cache::new(&model), ids.len());
            let losses = ids[1..].iter().zip(&logits).map(|(id, y)| -probabilities(y, 1.0, 0)[*id as usize].ln());
            println!("loss: {:.4}", losses.sum::<f64>() / (ids.len() - 1) as f64);
        }
        "check" => {
            let model = Model::open(directory, gpu);
            let list = |text: &str| -> Vec<u32> { text.split(',').map(|v| v.parse().unwrap()).collect() };
            let (prompt, guesses) = (list(&rest[0]), list(&rest[1]));
            let logits = model.logits(&[prompt, guesses.clone()].concat(), &mut Cache::new(&model), guesses.len() + 1);
            let answers: Vec<u32> = logits.iter().map(|y| best(y)).collect();
            let right = speculate::count_right(&guesses, &answers);
            println!("accepted: {right}\nnext: {}", answers[right]);
        }
        "speculate" => {
            let (model, draft) = (Model::open(directory, gpu), Model::open(Path::new(&rest[0]), gpu));
            let tokenizer = Tokenizer::open(directory);
            let mut prompt = vec![tokenizer.special.bos];
            prompt.extend(tokenizer.encode(&rest[3]));
            let (k, count) = (rest[1].parse().unwrap(), rest[2].parse().unwrap());
            let (out, passes) = speculate::greedy(&model, &draft, &prompt, k, count, |token| tokenizer.stops(token));
            write_line(&tokenizer.decode(&out));
            println!("passes: {passes}");
        }
        "speculative-sample" => {
            let (model, draft) = (Model::open(directory, gpu), Model::open(Path::new(&rest[0]), gpu));
            let n = numbers(&rest[1..]);
            speculate::sample(&model, &draft, &n[3..], n[0] as usize, n[1] as usize, n[2] as usize);
        }
        command => {
            eprintln!("Unknown command: {command}");
            process::exit(1);
        }
    }
}
