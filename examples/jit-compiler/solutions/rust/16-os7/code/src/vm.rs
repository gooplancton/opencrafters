//! State shared by the interpreter and compiled code.

use std::io::{BufWriter, Stdout, Write};

pub const MAX_DEPTH: u64 = 10_000;

/// Compiled code keeps a pointer to this struct in a register and accesses
/// its first fields directly: their order (and `repr(C)`) matters.
#[repr(C)]
pub struct Vm {
    pub mem_ptr: *mut i64,
    pub mem_len: u64,
    pub depth: u64,
    /// The stack pointer to restore when compiled code traps.
    pub saved_sp: u64,
    /// The code of the trap that stopped compiled code, or 0.
    pub trap: u64,
    pub memory: Vec<i64>,
    pub out: BufWriter<Stdout>,
}

pub const MEM_PTR: i32 = 0;
pub const MEM_LEN: i32 = 8;
pub const DEPTH: i32 = 16;
pub const SAVED_SP: i32 = 24;
pub const TRAP: i32 = 32;

impl Vm {
    pub fn new(memory: usize) -> Vm {
        let mut memory = vec![0; memory];
        Vm {
            mem_ptr: memory.as_mut_ptr(),
            mem_len: memory.len() as u64,
            depth: 0,
            saved_sp: 0,
            trap: 0,
            memory,
            out: BufWriter::new(std::io::stdout()),
        }
    }

    pub fn print(&mut self, value: i64) {
        let _ = writeln!(self.out, "{value}");
    }
}

/// Called by compiled code, with the platform's C calling convention.
pub extern "C" fn print_helper(vm: *mut Vm, value: i64) {
    unsafe { (*vm).print(value) }
}
