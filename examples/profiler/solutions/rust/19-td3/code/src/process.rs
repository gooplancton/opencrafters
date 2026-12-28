//! The memory of a running program: its modules, and walking its stack.

use crate::elf::Elf;
use crate::unwind_table::{Cfa, Rule};
use std::collections::HashMap;
use std::fs;
use std::rc::Rc;

struct Module {
    start: u64,
    end: u64,
    offset: u64,
    elf: Option<Rc<Elf>>, // None if there's no file
}

/// A place in the code. For callers, it's inside of the call instruction.
pub struct Frame {
    pub elf: Option<Rc<Elf>>,
    pub address: u64, // in the file
}

impl Frame {
    pub fn function(&self) -> &str {
        self.elf.as_ref().and_then(|e| e.resolve(self.address)).map_or("??", |f| &f.name)
    }
}

#[derive(Clone, Copy)]
pub struct Registers {
    pub pc: u64,
    pub sp: u64,
    pub fp: u64,
    pub lr: u64, // only on arm64
}

pub struct Process {
    pub pid: i32,
    modules: Vec<Module>,
    files: HashMap<String, Option<Rc<Elf>>>,
}

/// Reads the stack in larger pieces: a system call for each word would be slow.
struct Stack {
    pid: i32,
    start: u64,
    data: Vec<u8>,
}

impl Stack {
    fn read(&mut self, address: u64, size: usize) {
        self.start = address;
        self.data.resize(size, 0);
        let local = libc::iovec { iov_base: self.data.as_mut_ptr().cast(), iov_len: size };
        let remote = libc::iovec { iov_base: address as *mut _, iov_len: size };
        let n = unsafe { libc::process_vm_readv(self.pid, &local, 1, &remote, 1, 0) };
        self.data.truncate(n.max(0) as usize);
    }

    fn word(&mut self, address: u64) -> Option<u64> {
        if address < self.start || address.checked_add(8)? > self.start + self.data.len() as u64 {
            // Up to the end of a page, since the next one may not exist.
            let in_page = (address % 4096) as usize;
            self.read(address, 16384 - in_page);
            if self.data.len() < 8 {
                self.read(address, 4096 - in_page);
            }
        }
        let at = (address - self.start) as usize;
        Some(u64::from_le_bytes(self.data.get(at..at + 8)?.try_into().ok()?))
    }
}

impl Process {
    pub fn new(pid: i32) -> Self {
        Process { pid, modules: Vec::new(), files: HashMap::new() }
    }

    fn load_modules(&mut self) {
        let maps = fs::read_to_string(format!("/proc/{}/maps", self.pid)).unwrap_or_default();
        self.modules.clear();
        for line in maps.lines() {
            // 7f12a000-7f12c000 r-xp 00002000 fd:01 1234      /usr/lib/libexample.so
            let mut fields = line.splitn(6, ' ');
            let (Some(range), Some(permissions), Some(offset)) = (fields.next(), fields.next(), fields.next()) else { continue };
            let Some((start, end)) = range.split_once('-') else { continue };
            if permissions.as_bytes().get(2) != Some(&b'x') {
                continue;
            }
            let hex = |s| u64::from_str_radix(s, 16).unwrap_or(0);
            let path = fields.nth(2).unwrap_or("").trim_start();
            let elf = path.starts_with('/').then(|| {
                let open = || Elf::open(path).map(Rc::new);
                self.files.entry(path.to_string()).or_insert_with(open).clone()
            });
            self.modules.push(Module { start: hex(start), end: hex(end), offset: hex(offset), elf: elf.flatten() });
        }
    }

    fn module(&mut self, pc: u64) -> Option<&Module> {
        let inside = |m: &Module| (m.start..m.end).contains(&pc);
        if !self.modules.iter().any(inside) {
            self.load_modules(); // it may have loaded a library since
        }
        self.modules.iter().find(|m| inside(m))
    }

    /// The function a thread is in, its caller, and so on.
    pub fn unwind(&mut self, mut regs: Registers, max: usize) -> Vec<Frame> {
        let mut stack = Stack { pid: self.pid, start: 0, data: Vec::new() };
        let mut frames = Vec::new();
        while frames.len() < max {
            let first = frames.is_empty();
            // A return address is after the call. The call itself is what we want,
            // it could be the last instruction of its function.
            let pc = if first { regs.pc } else { regs.pc - 1 };
            let frame = match self.module(pc) {
                Some(Module { elf: Some(elf), start, offset, .. }) => {
                    Frame { address: elf.address(pc - start + offset), elf: Some(elf.clone()) }
                }
                Some(_) => Frame { elf: None, address: pc },
                None if first => Frame { elf: None, address: pc },
                None => break, // garbage
            };
            let caller = caller(&frame, &regs, &mut stack, first);
            frames.push(frame);
            match caller {
                Some(caller) => regs = caller,
                None => break,
            }
        }
        frames
    }
}

/// The registers of the calling function, at the time of the call.
fn caller(frame: &Frame, regs: &Registers, stack: &mut Stack, first: bool) -> Option<Registers> {
    let row = frame.elf.as_ref().and_then(|elf| {
        let row = elf.unwind_row(frame.address)?;
        let Cfa::Register(register, offset) = row.cfa else { return None };
        let base = match register {
            r if r == elf.sp_register() => regs.sp,
            r if r == elf.fp_register() => regs.fp,
            _ => return None,
        };
        Some((base.wrapping_add_signed(offset), row))
    });
    let mut caller = Registers { pc: 0, sp: 0, fp: 0, lr: 0 };
    if let Some((cfa, row)) = row {
        if cfa < regs.sp || (!first && cfa == regs.sp) {
            return None;
        }
        caller.sp = cfa;
        caller.pc = match row.ra {
            Rule::Offset(offset) => stack.word(cfa.wrapping_add_signed(offset))?,
            Rule::Same if first => regs.lr, // arm64: still in its register
            _ => return None,               // undefined: the first function of a thread
        };
        caller.fp = match row.fp {
            Rule::Offset(offset) => stack.word(cfa.wrapping_add_signed(offset))?,
            _ => regs.fp,
        };
    } else {
        // No table: follow the frame pointers.
        if regs.fp < regs.sp || regs.fp % 8 != 0 {
            return None;
        }
        caller.fp = stack.word(regs.fp)?;
        caller.pc = stack.word(regs.fp + 8)?;
        caller.sp = regs.fp + 16;
    }
    if cfg!(target_arch = "aarch64") {
        caller.pc &= 0xffff_ffff_ffff; // the upper bits can hold a signature
    }
    (caller.pc != 0).then_some(caller)
}
