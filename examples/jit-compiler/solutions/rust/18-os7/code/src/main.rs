//! Reference solution for every stage of "Build your own JIT compiler".

#[cfg(target_arch = "aarch64")]
mod aarch64;
mod exec_mem;
mod interp;
mod jit;
mod opt;
mod program;
mod vm;
#[cfg(target_arch = "x86_64")]
mod x86_64;

use std::env;
use std::fs;
use std::io::Write;
use std::process;

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        eprintln!("Usage: {} run|jit|tiered <program> [args...]", args[0]);
        process::exit(2);
    }
    let source = fs::read_to_string(&args[2]).unwrap_or_else(|e| fail(&format!("could not read {}: {e}", args[2])));
    let program = program::parse(&source).unwrap_or_else(|e| fail(&e));

    // main's arguments go in r0, r1, ...
    let mut regs = [0i64; program::NUM_REGS];
    for (reg, arg) in regs.iter_mut().zip(&args[3..]) {
        *reg = arg.parse().unwrap_or_else(|_| fail(&format!("bad argument `{arg}`")));
    }

    let mut vm = vm::Vm::new(program.memory);
    let result = match args[1].as_str() {
        "run" => interp::Interpreter::<false>::new(&program).call(&mut vm, program.main, &regs[..4]),
        "jit" => jit::Compiled::new(&program, program.main, None).run(&mut vm, &regs),
        "tiered" => interp::Interpreter::<true>::new(&program).call(&mut vm, program.main, &regs[..4]),
        command => fail(&format!("unknown command `{command}`")),
    };
    if let Ok(value) = result {
        vm.print(value);
    }
    let _ = vm.out.flush();
    if let Err(trap) = result {
        eprintln!("trap: {}", trap.message());
        process::exit(1);
    }
}

fn fail(message: &str) -> ! {
    eprintln!("error: {message}");
    process::exit(2);
}
