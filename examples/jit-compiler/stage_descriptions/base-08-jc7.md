In this stage, you'll compile the instructions that need more care: `div`, `rem`, `shl`, `shr` and the comparisons. After that, your compiler handles all the arithmetic of the bytecode.

They fit in the same templates as before: load the operands, compute, store the result.

### Comparisons

`cmp` compares two registers, but doesn't store the result in a register. It sets the CPU's **flags**, a few hidden bits that remember how the comparison went. A second instruction reads them: `setl al` on x86-64 and `cset x9, lt` on arm64 write 1 if the first number was less than the second, and 0 if not. Many other instructions change the flags too, so keep the two together.

### x86-64

| Bytes           | Instruction                                              |
|-----------------|----------------------------------------------------------|
| `48 d3 e0`      | `shl rax, cl`                                            |
| `48 d3 f8`      | `sar rax, cl`: shifts right, copying the sign            |
| `48 99`         | `cqo`: copies the sign of `rax` to all of `rdx`          |
| `48 f7 f9`      | `idiv rcx`: quotient in `rax`, remainder in `rdx`        |
| `48 f7 d8`      | `neg rax`                                                |
| `48 89 d0`      | `mov rax, rdx`                                           |
| `48 39 c8`      | `cmp rax, rcx`                                           |
| `48 83 f9 ff`   | `cmp rcx, -1`                                            |
| `0f 94 c0`      | `sete al` (`95` `setne`, `9c` `setl`, `9e` `setle`)      |
| `48 0f b6 c0`   | `movzx rax, al`                                          |
| `75` offset     | `jne`: jumps if the two numbers were different           |
| `eb` offset     | `jmp`: always jumps                                      |

`al` and `cl` are the lowest bytes of `rax` and `rcx`. `sete` only writes that one byte, and `movzx` sets the rest of the register to 0.

If you use other registers: for `39`, the first operand is `rm`, and for `0f b6`, it's `reg`. `d3` and `f7` work on a single register, in `rm`. Their `reg` field selects the operation.

**`idiv` divides a 128-bit number**, with its high half in `rdx` and its low half in `rax`. To divide the 64-bit number in `rax`, extend it to 128 bits with `cqo` first.

**`idiv` crashes** if the quotient doesn't fit in 64 bits. That happens for `MIN / -1`, where `MIN` is the smallest integer, `-9223372036854775808`: the system stops your program with the signal `SIGFPE`. So a divisor of -1 has to go around the `idiv`. What are the quotient and the remainder of any number divided by -1?

You'll need two small jumps for that. Their offset is one signed byte: the number of bytes to skip, counted from the end of the jump.

### arm64

| Word                                       | Instruction                                       |
|--------------------------------------------|---------------------------------------------------|
| `0x9ac00c00 \| m << 16 \| n << 5 \| d`     | `sdiv xd, xn, xm`                                 |
| `0x9ac02000 \| ...`                        | `lsl` (shift left), with the same fields          |
| `0x9ac02800 \| ...`                        | `asr` (shift right, copying the sign)             |
| `0x9b008000 \| m << 16 \| a << 10 \| n << 5 \| d` | `msub xd, xn, xm, xa`: `a - n * m`         |
| `0xeb00001f \| m << 16 \| n << 5`          | `cmp xn, xm`                                      |
| `0x9a9f17e0 \| d`                          | `cset xd, eq`                                     |
| `0x9a9f07e0 \| d`                          | `cset xd, ne`                                     |
| `0x9a9fa7e0 \| d`                          | `cset xd, lt`                                     |
| `0x9a9fc7e0 \| d`                          | `cset xd, le`                                     |

There's no remainder instruction: use `sdiv`, then `msub`. `MIN / -1` wraps around, as it should.

### Tests

```bash
$ ./your_program.sh jit remainder.jasm -7 2
-1
```

The tester will check every instruction, including with the same register as operand and destination, then run random programs that mix all the arithmetic. Nothing divides by zero yet.

### Notes

- Both architectures only look at the low 6 bits of a 64-bit shift count, just like the bytecode.
- The rules of the bytecode haven't changed: when a result surprises you, compare it with what `run` prints.
