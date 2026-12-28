use std::env;
use std::fs;
use std::mem;
use std::process::{exit, Command};
use std::time::Instant;

fn seconds(t: libc::timeval) -> f64 {
    t.tv_sec as f64 + t.tv_usec as f64 / 1e6
}

fn stat(output: &str, command: &[String]) -> i32 {
    let begin = Instant::now();
    let child = match Command::new(&command[0]).args(&command[1..]).spawn() {
        Ok(child) => child,
        Err(error) => {
            eprintln!("{}: {error}", command[0]);
            return 127; // like a shell
        }
    };

    // Rust's wait() doesn't tell how much CPU time the program used. wait4 does.
    let mut status = 0;
    let mut usage: libc::rusage = unsafe { mem::zeroed() };
    if unsafe { libc::wait4(child.id() as i32, &mut status, 0, &mut usage) } < 0 {
        return 1;
    }
    let wall = begin.elapsed().as_secs_f64();
    let signaled = libc::WIFSIGNALED(status);

    // Uncomment the code below to pass the first stage
    // let end = if signaled {
    //     format!("signal: {}", libc::WTERMSIG(status))
    // } else {
    //     format!("exit: {}", libc::WEXITSTATUS(status))
    // };
    // let (user, sys) = (seconds(usage.ru_utime), seconds(usage.ru_stime));
    // let text = format!("wall: {wall:.3}\nuser: {user:.3}\nsys: {sys:.3}\n{end}\n");
    // fs::write(output, text).expect("could not write the output file");

    // End like the program did.
    if signaled {
        128 + libc::WTERMSIG(status)
    } else {
        libc::WEXITSTATUS(status)
    }
}

fn main() {
    // You can use print statements as follows for debugging, they'll be visible when running tests.
    eprintln!("Logs from your program will appear here!");

    // stat -o <file> -- <command> [arguments...]
    let args: Vec<String> = env::args().collect();
    if args.len() >= 6 && args[1] == "stat" && args[2] == "-o" && args[4] == "--" {
        exit(stat(&args[3], &args[5..]));
    }
    eprintln!("Usage: {} stat -o <file> -- <command> [arguments...]", args[0]);
    exit(1);
}
