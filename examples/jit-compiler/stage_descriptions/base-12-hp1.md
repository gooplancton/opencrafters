In this stage, you'll compile `print`. Printing is too complicated for machine code written by hand, so your code will call a Rust function to do it.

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

That only works if the function was called with an aligned stack too, all the way up to the entry stub. Count everything the stub does to `rsp` before it calls `main`, including the registers it pushes.

### Tests

The sieve prints the primes below its argument, then returns the argument. That's the 20 at the end:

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

The tester will run this sieve, print from functions that use between 0 and 16 registers, run random programs, and check the stack pointer when your code calls something outside of it.

### Notes

- Output from your helper and the result of `main` must end up in the right order. If they use different buffers, flush them carefully.
- Only call helpers for things that are rare or slow anyway: a call costs much more than a few machine instructions.
