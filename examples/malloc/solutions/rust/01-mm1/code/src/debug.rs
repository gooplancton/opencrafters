//! Logging that is safe to use inside an allocator. `println!` and `format!`
//! allocate memory, and then you'd be calling yourself. `debug_log!` only uses
//! the stack.

use std::fmt::{self, Write};

pub struct Line {
    bytes: [u8; 512],
    len: usize,
}

impl Write for Line {
    fn write_str(&mut self, s: &str) -> fmt::Result {
        for &b in s.as_bytes() {
            if self.len < self.bytes.len() - 1 {
                self.bytes[self.len] = b;
                self.len += 1;
            }
        }
        Ok(())
    }
}

#[allow(dead_code)]
pub fn log(args: fmt::Arguments) {
    let mut line = Line { bytes: [0; 512], len: 0 };
    let _ = line.write_fmt(args);
    line.bytes[line.len] = b'\n';
    unsafe { libc::write(2, line.bytes.as_ptr().cast(), line.len + 1) };
}

/// Like `eprintln!`, but doesn't allocate.
#[macro_export]
macro_rules! debug_log {
    ($($arg:tt)*) => { $crate::debug::log(format_args!($($arg)*)) };
}
