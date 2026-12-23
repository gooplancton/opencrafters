In this stage, you'll compile `load` and `store`. For that, your generated code has to know where the program's memory is.

### The context

It's convenient to keep all of the runtime's state in one struct, and a pointer to it in a callee-saved register, such as `r15` or `x19`, for the whole time compiled code runs:

```rust
#[repr(C)] // keeps the fields in this order
struct Context {
    memory: *mut i64, // at offset 0
    memory_len: u64,  // at offset 8
    // ...
}
```

Every function can then reach the memory through that register, without passing anything around.

### The entry stub

Rust expects its callee-saved registers back unchanged, so something has to save this one before it's used. That's the job of a small **entry stub**, the first code that Rust calls. It saves the callee-saved registers, sets up the context register, calls `main`, then restores everything and returns to Rust.

To save registers, x86-64 has `push`, which subtracts 8 from `rsp` and stores a register there, and `pop`, which does the reverse. `push` is `50 + r` and `pop` is `58 + r`, where `r` is the register's number. For `r8` to `r15`, put `41` in front and use the number minus 8: `push r15` is `41 57`. Pop in the opposite order. On arm64, use `str` and `ldr`, as for the slots.

### Accessing a cell

| Architecture | Code                                    | Instruction                    |
|--------------|-----------------------------------------|--------------------------------|
| x86-64       | `49 8b 8f` + 32-bit offset              | `mov rcx, [r15 + offset]`      |
| x86-64       | `48 8b 04 c1`                           | `mov rax, [rcx + rax * 8]`     |
| x86-64       | `48 89 14 c1`                           | `mov [rcx + rax * 8], rdx`     |
| arm64        | `0xf8607800 \| m << 16 \| n << 5 \| t`  | `ldr xt, [xn, xm, lsl 3]`      |
| arm64        | `0xf8207800 \| m << 16 \| n << 5 \| t`  | `str xt, [xn, xm, lsl 3]`      |

Each cell takes 8 bytes. That's why the index is multiplied by 8, or shifted left by 3.

### Tests

This program, `swap.jasm`, swaps two cells:

```
memory 2

func main
  const r2, 1
  store r3, r0
  store r2, r1
  load r4, r3
  load r5, r2
  store r3, r5
  store r2, r4
  load r0, r3
  ret r0
```

```bash
$ ./your_program.sh jit swap.jasm 5 8
8
```

The tester will check that memory starts at 0 and that functions share it, count primes with a sieve, run random programs, and check that a long loop over memory stays in generated code.

All accesses are in bounds in this stage, and nothing prints.

### Notes

- The entry stub is a function that Rust calls, so its own arguments (such as the context pointer) arrive in the registers in which `main` expects something else. Be careful about the order in which you move them.
- Loads and stores should be a few machine instructions each.
- The pointer in the context is only valid while the memory stays where it is: don't let the `Vec` behind it grow or get dropped.
