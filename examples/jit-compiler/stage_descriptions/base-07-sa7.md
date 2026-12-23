In this stage, you'll compile the arithmetic that takes a single machine instruction: `const`, `mov`, `add`, `sub`, `mul`, `and`, `or` and `xor`.

### The stack

A CPU only has a few registers, so functions keep the rest of their data on the **stack**, a block of memory that every program gets when it starts. A register called the **stack pointer** (`rsp` on x86-64, `sp` on arm64) holds the address of its top.

The stack grows **downward**, to lower addresses. To reserve 128 bytes, a function subtracts 128 from the stack pointer. Its data is then at the addresses from `rsp` to `rsp + 127`. Before it returns, it must add the 128 again.

In assembly, square brackets mean memory: `mov rax, [rsp + 8]` loads the 8 bytes at address `rsp + 8` into `rax`, and `mov [rsp + 8], rax` stores them. On arm64, that's `ldr x9, [sp, 8]` (load) and `str x9, [sp, 8]` (store).

### A simple plan

The easiest compiler that works is a **template compiler**. Reserve room for the 16 bytecode registers on the stack, 8 bytes for each (its **slot**), then translate every instruction on its own:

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

Around that goes a **prologue** that makes room on the stack, sets the slots to 0 and stores the arguments, and an **epilogue** that gives the room back and returns.

The arguments of a function arrive in `rdi`, `rsi`, `rdx` and `rcx` on x86-64, and in `x0` to `x3` on arm64. For Rust to put them there, the type you give to `transmute` needs four `i64` parameters. Pass 0 for arguments that are missing.

It's not fast yet, but it's simple, and faster than an interpreter already.

### x86-64

Machine registers are numbered `rax` 0, `rcx` 1, `rdx` 2, `rbx` 3, `rsp` 4, `rbp` 5, `rsi` 6, `rdi` 7, and `r8` to `r15`. Careful: the machine's `r8` to `r15` have nothing to do with the bytecode registers of the same name.

These encodings use `rax` and `rcx`, and `n` is a 32-bit offset from `rsp` or a constant (4 bytes, least significant first):

| Bytes                 | Instruction         | Bytes           | Instruction         |
|-----------------------|---------------------|-----------------|---------------------|
| `48 81 ec` n          | `sub rsp, n`        | `48 29 c8`      | `sub rax, rcx`      |
| `48 81 c4` n          | `add rsp, n`        | `48 21 c8`      | `and rax, rcx`      |
| `48 8b 84 24` n       | `mov rax, [rsp+n]`  | `48 09 c8`      | `or rax, rcx`       |
| `48 8b 8c 24` n       | `mov rcx, [rsp+n]`  | `48 31 c8`      | `xor rax, rcx`      |
| `48 89 84 24` n       | `mov [rsp+n], rax`  | `48 0f af c1`   | `imul rax, rcx`     |
| `48 01 c8`            | `add rax, rcx`      |                 |                     |

To use other registers, build these bytes yourself. After the prefix `48` comes the **opcode**, which says what to do (`01` for `add`, or two bytes in the case of `0f af`), then a byte called **ModRM**, which says with what:

- ModRM names two operands, in fields called `reg` and `rm`. Its value is `mod << 6 | (reg & 7) << 3 | (rm & 7)`.
- With `mod` 3, both are registers: `48 01 c8` has `reg` = 1 (`rcx`) and `rm` = 0 (`rax`).
- With `mod` 2, `rm` is an address in a register, plus a 32-bit offset. `rsp` and `r12` are special as a base: they need an extra byte, `24`.
- The opcode decides which field comes first. For `01`, `09`, `21`, `29`, `31` and `89`, the first operand (the destination) is `rm`. For `8b` and `0f af`, it's `reg`.
- The **REX** prefix `48` means "64-bit operands". Add 4 if the register in the `reg` field is `r8` or higher, and 1 for the one in the `rm` field.
- `mov` with a 64-bit constant has no ModRM: the register's number is added to `b8`. `48 b9` is for `rcx`, and `49 b8` for `r8`.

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
| `0x8a000000 \| ...`                        | `and`                                             |
| `0xaa000000 \| ...`                        | `orr` (with `n` = 31, it's `mov xd, xm`)          |
| `0xca000000 \| ...`                        | `eor` (exclusive or)                              |

The stack pointer must always be a multiple of 16.

### Tests

```bash
$ ./your_program.sh jit add.jasm 40 2
42
```

The tester will check each of these instructions, including with the same register as operand and destination, then run random programs made of them.

It will also count the machine instructions that run in your generated code: a program of 60 arithmetic instructions can't take fewer than 60. Compiling the result of the interpreter won't pass.

### Notes

- Put the code that produces bytes in its own type, with one method per machine instruction. You'll use it in every stage from here.
- When something crashes, write your code to a file and disassemble it with `objdump` (the README has the commands). A wrong encoding is usually obvious there.
