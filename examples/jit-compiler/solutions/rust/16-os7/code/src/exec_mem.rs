//! Executable memory: mapped writable, then switched to executable. It's
//! never both at the same time (W^X).

use std::ffi::{c_int, c_long, c_void};

// std already links the C library, so its functions only need declaring.
extern "C" {
    fn mmap(addr: *mut c_void, len: usize, prot: c_int, flags: c_int, fd: c_int, offset: c_long) -> *mut c_void;
    fn mprotect(addr: *mut c_void, len: usize, prot: c_int) -> c_int;
    fn munmap(addr: *mut c_void, len: usize) -> c_int;
}

const PROT_READ: c_int = 1;
const PROT_WRITE: c_int = 2;
const PROT_EXEC: c_int = 4;
const MAP_PRIVATE: c_int = 0x02;
const MAP_ANONYMOUS: c_int = 0x20; // on Linux

pub struct ExecMem {
    ptr: *mut u8,
    len: usize,
}

impl ExecMem {
    pub fn new(code: &[u8]) -> ExecMem {
        let len = code.len();
        unsafe {
            let ptr = mmap(std::ptr::null_mut(), len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            assert!(ptr as isize != -1, "mmap failed: {}", std::io::Error::last_os_error());
            let ptr = ptr as *mut u8;
            std::ptr::copy_nonoverlapping(code.as_ptr(), ptr, len);
            flush_instruction_cache(ptr, len);
            let status = mprotect(ptr as *mut c_void, len, PROT_READ | PROT_EXEC);
            assert!(status == 0, "mprotect failed: {}", std::io::Error::last_os_error());
            ExecMem { ptr, len }
        }
    }

    pub fn ptr(&self) -> *const u8 {
        self.ptr
    }
}

impl Drop for ExecMem {
    fn drop(&mut self) {
        unsafe {
            munmap(self.ptr as *mut c_void, self.len);
        }
    }
}

/// x86-64 keeps its instruction cache coherent with writes.
#[cfg(target_arch = "x86_64")]
fn flush_instruction_cache(_ptr: *mut u8, _len: usize) {}

/// arm64 doesn't: write the new code back from the data cache, then drop
/// stale lines from the instruction cache.
#[cfg(target_arch = "aarch64")]
fn flush_instruction_cache(ptr: *mut u8, len: usize) {
    use std::arch::asm;
    let (start, end) = (ptr as usize, ptr as usize + len);
    unsafe {
        let ctr: usize;
        asm!("mrs {}, ctr_el0", out(reg) ctr);
        let dcache_line = 4usize << ((ctr >> 16) & 0xf);
        let icache_line = 4usize << (ctr & 0xf);
        let mut line = start & !(dcache_line - 1);
        while line < end {
            asm!("dc cvau, {}", in(reg) line);
            line += dcache_line;
        }
        asm!("dsb ish");
        let mut line = start & !(icache_line - 1);
        while line < end {
            asm!("ic ivau, {}", in(reg) line);
            line += icache_line;
        }
        asm!("dsb ish", "isb");
    }
}
