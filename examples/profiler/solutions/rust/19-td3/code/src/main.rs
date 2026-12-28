//! How the pieces fit together:
//!
//!   main.rs          reads the command line, and writes the profiles.
//!   tracer.rs        starts a program, and stops its threads to take samples.
//!   process.rs       a running program's libraries, and walking its stacks.
//!   elf.rs           reads executables and libraries: sections and symbols.
//!   unwind_table.rs  reads .eh_frame: how to find the caller of a function.
//!   lines.rs         reads .debug_line: which source line an instruction belongs to.
//!   report.rs        commands that work on profiles, not on programs.

mod elf;
mod lines;
mod process;
mod reader;
mod report;
mod tracer;
mod unwind_table;

use elf::{Elf, AARCH64};
use process::Frame;
use std::collections::BTreeMap;
use std::env;
use std::fmt::Write as _;
use std::fs;
use std::io::{self, BufRead, Write as _};
use std::mem;
use std::process::{exit, Command};
use std::time::{Duration, Instant};
use tracer::Options;
use unwind_table::{Cfa, Rule};

const INTERVAL: Duration = Duration::from_millis(2);

type Counts = BTreeMap<String, u64>;

// --- stat

fn stat(output: &str, command: &[String]) -> io::Result<i32> {
    let begin = Instant::now();
    let child = match Command::new(&command[0]).args(&command[1..]).spawn() {
        Ok(child) => child,
        Err(error) => {
            eprintln!("{}: {error}", command[0]);
            return Ok(127); // like a shell
        }
    };
    let mut status = 0;
    let mut usage: libc::rusage = unsafe { mem::zeroed() };
    if unsafe { libc::wait4(child.id() as i32, &mut status, 0, &mut usage) } < 0 {
        return Err(io::Error::last_os_error());
    }
    let wall = begin.elapsed().as_secs_f64();
    let seconds = |t: libc::timeval| t.tv_sec as f64 + t.tv_usec as f64 / 1e6;
    let (end, code) = if libc::WIFSIGNALED(status) {
        let signal = libc::WTERMSIG(status);
        (format!("signal: {signal}"), 128 + signal)
    } else {
        let code = libc::WEXITSTATUS(status);
        (format!("exit: {code}"), code)
    };
    let (user, sys) = (seconds(usage.ru_utime), seconds(usage.ru_stime));
    fs::write(output, format!("wall: {wall:.3}\nuser: {user:.3}\nsys: {sys:.3}\n{end}\n"))?;
    Ok(code)
}

// --- Profiles

fn write_top(counts: &Counts) -> String {
    let total: u64 = counts.values().sum();
    let mut rows: Vec<_> = counts.iter().collect(); // sorted by name
    rows.sort_by_key(|(_, &count)| std::cmp::Reverse(count));
    let mut text = format!("samples: {total}\n");
    for (name, &count) in rows {
        let _ = writeln!(text, "{:.1}% {count} {name}", 100.0 * count as f64 / total as f64);
    }
    text
}

fn write_snapshot(frame: Option<Frame>) -> String {
    let Some(frame) = frame else { return "function: none\n".into() };
    let module = frame.elf.as_ref().and_then(|e| e.path.rsplit('/').next()).unwrap_or("??");
    format!("function: {}\nmodule: {module}\n", frame.function())
}

fn syscall_name(number: i64) -> String {
    let name = match number {
        libc::SYS_read => "read",
        libc::SYS_write => "write",
        libc::SYS_nanosleep => "nanosleep",
        libc::SYS_clock_nanosleep => "clock_nanosleep",
        libc::SYS_futex => "futex",
        libc::SYS_wait4 => "wait4",
        libc::SYS_epoll_pwait => "epoll_pwait",
        libc::SYS_ppoll => "ppoll",
        libc::SYS_accept4 => "accept4",
        libc::SYS_recvfrom => "recvfrom",
        // These are missing on arm64.
        #[cfg(target_arch = "x86_64")]
        libc::SYS_epoll_wait => "epoll_wait",
        #[cfg(target_arch = "x86_64")]
        libc::SYS_poll => "poll",
        #[cfg(target_arch = "x86_64")]
        libc::SYS_select => "select",
        _ => return format!("[syscall_{number}]"),
    };
    format!("[{name}]")
}

fn folded(frames: &[Frame], syscall: Option<i64>) -> String {
    let mut names: Vec<String> = frames.iter().rev().map(|f| f.function().to_string()).collect();
    names.extend(syscall.map(syscall_name));
    names.join(";")
}

/// The commands that run a program: <name> -o <file> [options] -- <command> [arguments...]
fn profile(name: &str, args: &[String]) -> io::Result<i32> {
    let mut options = Options { interval: INTERVAL, first: INTERVAL, once: false, wall: false, max_frames: 1 };
    let mut output = None;
    let mut args = args.iter();
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "-o" => output = args.next(),
            "--after" => {
                let ms = args.next().and_then(|ms| ms.parse().ok()).unwrap_or_else(|| usage());
                options.first = Duration::from_millis(ms);
            }
            "--wall" => options.wall = true,
            "--" => break,
            _ => usage(),
        }
    }
    let command = args.as_slice();
    let Some(output) = output.filter(|_| !command.is_empty()) else { usage() };

    let mut counts = Counts::new();
    let mut add = |name: String| *counts.entry(name).or_default() += 1;
    let (code, text) = match name {
        "stat" => return stat(output, command),
        "snapshot" => {
            options.once = true;
            let mut found = None;
            let code = tracer::run(command, &options, &mut |frames, _| {
                found = frames.first().map(|f| Frame { elf: f.elf.clone(), address: f.address });
            });
            (code, write_snapshot(found))
        }
        "top" => {
            let code = tracer::run(command, &options, &mut |frames, _| add(frames[0].function().to_string()));
            (code, write_top(&counts))
        }
        "hot" => {
            let code = tracer::run(command, &options, &mut |frames, _| {
                let (file, line) = frames[0].elf.as_ref().map_or(("??", 0), |e| e.line(frames[0].address));
                add(format!("{file}:{line}"));
            });
            (code, write_top(&counts))
        }
        _ => {
            options.max_frames = 1024;
            let code = tracer::run(command, &options, &mut |frames, syscall| add(folded(frames, syscall)));
            (code, counts.iter().map(|(stack, count)| format!("{stack} {count}\n")).collect())
        }
    };
    fs::write(output, text)?;
    Ok(code)
}

// --- Commands that read files

fn open(path: &str) -> Elf {
    Elf::open(path).unwrap_or_else(|| {
        eprintln!("{path} isn't a 64-bit ELF file");
        exit(1);
    })
}

/// Reads addresses from stdin, and prints an answer for each.
fn for_addresses(path: &str, answer: impl Fn(&Elf, u64) -> String) -> io::Result<()> {
    let elf = open(path);
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line?;
        let address = u64::from_str_radix(line.trim().trim_start_matches("0x"), 16).unwrap_or(0);
        writeln!(out, "{}", answer(&elf, address))?;
    }
    out.flush()
}

fn symbols(path: &str) -> io::Result<()> {
    let mut out = io::BufWriter::new(io::stdout().lock());
    for f in &open(path).functions {
        writeln!(out, "{:#x} {} {}", f.address, f.size, f.name)?;
    }
    out.flush()
}

fn describe_row(elf: &Elf, address: u64) -> String {
    let Some(row) = elf.unwind_row(address) else { return "none".into() };
    let (sp, fp) = if elf.machine == AARCH64 { ("sp", "x29") } else { ("rsp", "rbp") };
    let rule = |rule| match rule {
        Rule::Same => "same".to_string(),
        Rule::Offset(offset) => format!("cfa{offset:+}"),
        Rule::Undefined => "undefined".into(),
        Rule::Expression => "expr".into(),
        Rule::Register => "register".into(),
    };
    let cfa = match row.cfa {
        Cfa::Expression => "expr".into(),
        Cfa::Register(r, offset) if r == elf.sp_register() => format!("{sp}{offset:+}"),
        Cfa::Register(r, offset) if r == elf.fp_register() => format!("{fp}{offset:+}"),
        Cfa::Register(r, offset) => format!("r{r}{offset:+}"),
    };
    format!("cfa={cfa} {fp}={} ra={}", rule(row.fp), rule(row.ra))
}

fn usage() -> ! {
    eprintln!("Usage: your_program.sh stat|snapshot|top|stacks|hot -o <file> [--after <ms>] [--wall] -- <command> [arguments...]");
    eprintln!("       your_program.sh symbols|resolve|fde|cfi|lines <ELF file>");
    eprintln!("       your_program.sh report|flamegraph|topdown <file>");
    eprintln!("       your_program.sh diff <before> <after>");
    exit(1);
}

fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    let (name, path) = match &args[..] {
        [name, path, ..] => (name.as_str(), path.as_str()),
        _ => usage(),
    };
    let result = match name {
        "stat" | "snapshot" | "top" | "stacks" | "hot" => match profile(name, &args[1..]) {
            Ok(code) => exit(code),
            Err(error) => Err(error),
        },
        "symbols" => symbols(path),
        "resolve" => for_addresses(path, |elf, a| {
            elf.resolve(a).map_or("??".into(), |f| format!("{}+{:#x}", f.name, a - f.address))
        }),
        "fde" => for_addresses(path, |elf, a| elf.fde(a).map_or("none".into(), |f| format!("{:#x}-{:#x}", f.start, f.end))),
        "cfi" => for_addresses(path, describe_row),
        "lines" => for_addresses(path, |elf, a| {
            let (file, line) = elf.line(a);
            format!("{file}:{line}")
        }),
        "report" => report::report(path),
        "flamegraph" => report::flamegraph(path),
        "topdown" => report::topdown(path),
        "diff" if args.len() == 3 => report::diff(path, &args[2]),
        _ => usage(),
    };
    if let Err(error) = result {
        eprintln!("{error}");
        exit(1);
    }
}
