In this stage, you'll run machine code that you wrote yourself, one byte at a time.

The new `jit` command does the same as `run`, but compiles the program instead of interpreting it. For now, every program is one `const` and a `ret` of the same register, so you don't have to decide yet where the bytecode's registers live.

### Machine code

A CPU has its own **registers**: a few very fast variables, built into the hardware, that most instructions work on. On x86-64 they have names like `rax`, and on arm64 `x0` to `x30`.

A function is just bytes in memory that the CPU interprets as instructions. People write those as **assembly**, with one line per instruction. In this challenge, the destination always comes first: `mov rax, 42` puts 42 in `rax`.

For Rust to call your function, both sides have to agree on where arguments and results go. This agreement is called a **calling convention**, and `extern "C"` selects the one C uses on your platform. It puts the result in `rax` or `x0`, so these functions return 42:

**x86-64** (result in `rax`)

| Bytes                                 | Instruction         |
|---------------------------------------|---------------------|
| `48 b8 2a 00 00 00 00 00 00 00`       | `mov rax, 42`       |
| `c3`                                  | `ret`               |

The constant is the last 8 bytes of the `mov`, least significant byte first.

**arm64** (result in `x0`)

Every instruction is a 32-bit word, stored least significant byte first. A constant is built from 16-bit pieces. Below, `imm16` is one piece, `hw` is its position (0 for the lowest 16 bits, 3 for the highest), and `d` is the number of the destination register:

| Word                                     | Instruction                                                       |
|------------------------------------------|-------------------------------------------------------------------|
| `0xd2800000 \| hw << 21 \| imm16 << 5 \| d` | `movz xd, imm16, lsl 16*hw`: sets one piece, and the rest to 0  |
| `0xf2800000 \| hw << 21 \| imm16 << 5 \| d` | `movk xd, imm16, lsl 16*hw`: sets one piece, and keeps the rest |
| `0xd65f03c0`                             | `ret`                                                             |

So `movz x0, 42` is `0xd2800540`, and a full 64-bit constant takes one `movz` and up to three `movk`.

### Executable memory

A `Vec<u8>` won't do: the operating system doesn't let the CPU run code from ordinary memory. Ask for your own **pages** instead (the blocks, usually of 4096 bytes, for which the system keeps track of what's allowed), with these functions of the C library (Rust programs already link to it, so there's nothing to install):

```rust
use std::ffi::{c_int, c_long, c_void};

extern "C" {
    fn mmap(addr: *mut c_void, len: usize, prot: c_int, flags: c_int, fd: c_int, offset: c_long) -> *mut c_void;
    fn mprotect(addr: *mut c_void, len: usize, prot: c_int) -> c_int;
}

const PROT_READ: c_int = 1;
const PROT_WRITE: c_int = 2;
const PROT_EXEC: c_int = 4;
const MAP_PRIVATE: c_int = 0x02;
const MAP_ANONYMOUS: c_int = 0x20;
```

1. Map memory that's **readable and writable**. Pass a null pointer as `addr` to let the system choose the address, and `-1` as `fd` and 0 as `offset`, because no file is involved. The `flags` are `MAP_PRIVATE | MAP_ANONYMOUS`. `mmap` returns `-1` if it fails.
2. Copy your code into it.
3. On arm64, flush the instruction cache (see below).
4. Use `mprotect` to make it **readable and executable**. It returns 0 if it worked.
5. Turn the pointer into a function with `std::mem::transmute::<*const u8, extern "C" fn() -> i64>(ptr)`, and call it.

Memory must never be writable and executable at the same time. This rule is known as W^X ("write xor execute"): it stops attackers who can write to memory from running what they wrote.

### The instruction cache (arm64 only)

CPUs keep recently used instructions and data in separate caches. x86-64 CPUs keep them in sync, but arm64 CPUs don't: they may run whatever was at that address before. After you write code, tell the CPU about every cache line you touched:

```rust
use std::arch::asm;

unsafe fn flush_instruction_cache(start: usize, end: usize) {
    let ctr: usize;
    asm!("mrs {}, ctr_el0", out(reg) ctr);
    let data_line = 4usize << ((ctr >> 16) & 0xf);
    let instruction_line = 4usize << (ctr & 0xf);
    for line in (start & !(data_line - 1)..end).step_by(data_line) {
        asm!("dc cvau, {}", in(reg) line);
    }
    asm!("dsb ish");
    for line in (start & !(instruction_line - 1)..end).step_by(instruction_line) {
        asm!("ic ivau, {}", in(reg) line);
    }
    asm!("dsb ish", "isb");
}
```

If you forget, your code will work most of the time, which is worse than never.

### Tests

```bash
$ ./your_program.sh jit constant.jasm
42
```

The tester will check the results, then watch your program with `ptrace`, like a debugger, to make sure that:

- the CPU ran instructions from memory you made executable, and
- that memory was never writable and executable at the same time.

### Notes

- You only need code for the architecture you're running on. `#[cfg(target_arch = "x86_64")]` and `#[cfg(target_arch = "aarch64")]` let you support both.
- The tests run on Linux. On macOS, use `opencrafters test` rather than running `./your_program.sh` directly.
- You can leave the memory mapped until the program ends.
