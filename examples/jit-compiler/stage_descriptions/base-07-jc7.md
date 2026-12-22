In this stage, you'll compile straight-line code: every instruction of the arithmetic stage.

### A simple plan

The easiest compiler that works is a **template compiler**. Reserve room for the 16 bytecode registers on the stack, then translate every instruction on its own:

1. load the operands from their slots into machine registers,
2. do the operation,
3. store the result in its slot.

With `r0` in the first slot, `r1` in the next and so on, `add r2, r0, r1` becomes:

| x86-64                | arm64                |
|-----------------------|----------------------|
| `mov rax, [rsp]`      | `ldr x9, [sp]`       |
| `mov rcx, [rsp + 8]`  | `ldr x10, [sp, 8]`   |
| `add rax, rcx`        | `add x9, x9, x10`    |
| `mov [rsp + 16], rax` | `str x9, [sp, 16]`   |

Around that goes a **prologue** that makes room on the stack, sets the slots to 0 and stores the arguments, and an **epilogue** that gives the room back and returns. The arguments of a function arrive in `rdi`, `rsi`, `rdx` and `rcx` on x86-64, and in `x0` to `x3` on arm64.

It's not fast yet, but it's simple, and faster than an interpreter already.

### x86-64

Machine registers are numbered `rax` 0, `rcx` 1, `rdx` 2, `rbx` 3, `rsp` 4, `rbp` 5, `rsi` 6, `rdi` 7, and `r8` to `r15`. These encodings use `rax` and `rcx`, and `n` is a 32-bit offset from `rsp` or a constant (4 bytes, least significant first):

| Bytes                 | Instruction         | Bytes           | Instruction                                              |
|-----------------------|---------------------|-----------------|----------------------------------------------------------|
| `48 81 ec` n          | `sub rsp, n`        | `48 0f af c1`   | `imul rax, rcx`                                          |
| `48 81 c4` n          | `add rsp, n`        | `48 d3 e0`      | `shl rax, cl`                                            |
| `48 8b 84 24` n       | `mov rax, [rsp+n]`  | `48 d3 f8`      | `sar rax, cl`                                            |
| `48 8b 8c 24` n       | `mov rcx, [rsp+n]`  | `48 99`         | `cqo`: copies the sign of `rax` to all of `rdx`          |
| `48 89 84 24` n       | `mov [rsp+n], rax`  | `48 f7 f9`      | `idiv rcx`: divides `rdx:rax`; quotient in `rax`, remainder in `rdx` |
| `48 01 c8`            | `add rax, rcx`      | `48 39 c8`      | `cmp rax, rcx`                                           |
| `48 29 c8`            | `sub rax, rcx`      | `0f 94 c0`      | `sete al` (`95` `setne`, `9c` `setl`, `9e` `setle`)      |
| `48 21 c8`            | `and rax, rcx`      | `48 0f b6 c0`   | `movzx rax, al`                                          |
| `48 09 c8`            | `or rax, rcx`       | `48 89 d0`      | `mov rax, rdx`                                           |
| `48 31 c8`            | `xor rax, rcx`      | `48 f7 d8`      | `neg rax`                                                |

To use other registers, build these bytes yourself:

- The **REX** prefix `48` means "64-bit operands". Add 4 if the register in the `reg` field is `r8` or higher, and 1 for the one in the `rm` field.
- The last byte, **ModRM**, is `mod << 6 | (reg & 7) << 3 | (rm & 7)`. With `mod` 3, both are registers: `48 01 c8` has `reg` = 1 (`rcx`) and `rm` = 0 (`rax`).
- With `mod` 2, `rm` is an address in a register, plus a 32-bit offset. `rsp` and `r12` are special as a base: they need an extra byte, `24`.

**`idiv` crashes** if the quotient doesn't fit, and `MIN / -1` doesn't. Your program would die with `SIGFPE`. Handle a divisor of -1 separately: `48 83 f9 ff` is `cmp rcx, -1`, and `75` followed by an 8-bit offset from the end of the instruction is `jne`.

### arm64

Machine registers are `x0` to `x30`. Number 31 is the stack pointer or a register that's always zero, depending on the instruction. With `d` the destination, `n` and `m` the operands and `t` the register to load or store:

| Word                                       | Instruction                                       |
|--------------------------------------------|---------------------------------------------------|
| `0xd1000000 \| imm << 10 \| n << 5 \| d`   | `sub xd, xn, imm` (0 to 4095, also works on `sp`) |
| `0x91000000 \| imm << 10 \| n << 5 \| d`   | `add xd, xn, imm`                                 |
| `0xf9400000 \| (offset / 8) << 10 \| n << 5 \| t` | `ldr xt, [xn, offset]` (`n` = 31 is `sp`)  |
| `0xf9000000 \| (offset / 8) << 10 \| n << 5 \| t` | `str xt, [xn, offset]`                     |
| `0x8b000000 \| m << 16 \| n << 5 \| d`     | `add xd, xn, xm`                                  |
| `0xcb000000 \| ...`                        | `sub`, with the same fields                       |
| `0x9b007c00 \| ...`                        | `mul`                                             |
| `0x9ac00c00 \| ...`                        | `sdiv`                                            |
| `0x8a000000 \| ...`                        | `and`                                             |
| `0xaa000000 \| ...`                        | `orr` (with `n` = 31, it's `mov xd, xm`)          |
| `0xca000000 \| ...`                        | `eor` (exclusive or)                              |
| `0x9ac02000 \| ...`                        | `lsl`                                             |
| `0x9ac02800 \| ...`                        | `asr` (shift right, copying the sign)             |
| `0x9b008000 \| m << 16 \| a << 10 \| n << 5 \| d` | `msub xd, xn, xm, xa`: `a - n * m`         |
| `0xeb00001f \| m << 16 \| n << 5`          | `cmp xn, xm`                                      |
| `0x9a9f17e0 \| d`                          | `cset xd, eq`                                     |
| `0x9a9f07e0 \| d`                          | `cset xd, ne`                                     |
| `0x9a9fa7e0 \| d`                          | `cset xd, lt`                                     |
| `0x9a9fc7e0 \| d`                          | `cset xd, le`                                     |

There's no remainder instruction: use `sdiv`, then `msub`. `MIN / -1` wraps around, as it should. The stack pointer must always be a multiple of 16.

### Tests

```bash
$ ./your_program.sh jit add.jasm 40 2
42
```

The tester will check every instruction, including with the same register as operand and destination, then run random programs. Nothing divides by zero yet.

It will also count the machine instructions that run in your generated code: a program of 60 arithmetic instructions can't take fewer than 60. Compiling the result of the interpreter won't pass.

### Notes

- Both architectures only look at the low 6 bits of a 64-bit shift count, just like the bytecode.
- Put the code that produces bytes in its own type, with one method per machine instruction. You'll use it in every stage from here.
- When something crashes, write your code to a file and disassemble it with `objdump` (the README has the commands). A wrong encoding is usually obvious there.
