In this stage, you'll compile `load`, `store` and `print`. Printing is too complicated for machine code written by hand, so your code will call a Rust function to do it.

### Helpers

A Rust function that follows the C calling convention can be called from machine code:

```rust
extern "C" fn print_helper(context: *mut Context, value: i64) {
    // ...
}
```

`print_helper as *const () as u64` is its address. It's far away from your code, so load it into a register and call that:

| Architecture | Code                              | Instruction                 |
|--------------|-----------------------------------|-----------------------------|
| x86-64       | `48 b8` + 8 bytes, then `ff d0`   | `mov rax, imm64; call rax`  |
| arm64        | `movz`, `movk`..., then `0xd63f0000 \| n << 5` | `blr xn`       |

A helper can change every caller-saved register.

### Stack alignment

The calling convention also says that the stack pointer must be a multiple of **16** when a function gets called. The compiler of the helper relies on it, and some instructions crash if it isn't.

On arm64, the CPU checks this all the time. On x86-64, `call` itself pushes 8 bytes. So when your function starts, `rsp` is 8 more than a multiple of 16, and your prologue has to move it by an odd number of 8-byte words.

### The context

The generated code needs to know where the memory is. It's convenient to keep all of the runtime's state in one struct, and a pointer to it in a callee-saved register, such as `r15` or `x19`, for the whole time compiled code runs:

```rust
#[repr(C)] // keeps the fields in this order
struct Context {
    memory: *mut i64, // at offset 0
    memory_len: u64,  // at offset 8
    // ...
}
```

A small **entry stub** saves the callee-saved registers, sets up this register, calls `main`, then restores everything and returns to Rust.

To save registers, x86-64 has `push`, which subtracts 8 from `rsp` and stores a register there, and `pop`, which does the reverse. `push` is `50 + r` and `pop` is `58 + r`, where `r` is the register's number. For `r8` to `r15`, put `41` in front and use the number minus 8: `push r15` is `41 57`. Pop in the opposite order. On arm64, use `str` and `ldr`, as for the slots.

These instructions access a cell in memory:

| Architecture | Code                                    | Instruction                    |
|--------------|-----------------------------------------|--------------------------------|
| x86-64       | `49 8b 8f` + 32-bit offset              | `mov rcx, [r15 + offset]`      |
| x86-64       | `48 8b 04 c1`                           | `mov rax, [rcx + rax * 8]`     |
| x86-64       | `48 89 14 c1`                           | `mov [rcx + rax * 8], rdx`     |
| arm64        | `0xf8607800 \| m << 16 \| n << 5 \| t`  | `ldr xt, [xn, xm, lsl 3]`      |
| arm64        | `0xf8207800 \| m << 16 \| n << 5 \| t`  | `str xt, [xn, xm, lsl 3]`      |

### Tests

```bash
$ ./your_program.sh jit sieve.jasm 20
2
3
5
7
11
13
17
19
20
```

The tester will print from functions that use between 0 and 16 registers, run a prime number sieve and random programs, check the stack pointer when your code calls something outside of it, and check that a long loop over memory stays in generated code.

All accesses are in bounds in this stage.

### Notes

- The entry stub is a function that Rust calls, so its own arguments (such as the context pointer) arrive in the registers in which `main` expects something else. Be careful about the order in which you move them.
- Output from your helper and the result of `main` must end up in the right order. If they use different buffers, flush them carefully.
- Only call helpers for things that are rare or slow anyway. Loads and stores should be a few machine instructions.
