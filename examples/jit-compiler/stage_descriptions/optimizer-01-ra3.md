In this stage, you'll keep bytecode registers in machine registers.

Until now, every instruction loads its operands from the stack and stores its result there. Most of the machine code only moves values around. Compare these versions of `add r1, r1, r0`:

| With stack slots      | With registers     |
|-----------------------|--------------------|
| `mov rax, [rsp + 8]`  | `add r12, rbx`     |
| `mov rcx, [rsp]`      |                    |
| `add rax, rcx`        |                    |
| `mov [rsp + 8], rax`  |                    |

### Register allocation

There are 16 bytecode registers and fewer machine registers you can use, so some of them stay on the stack ("spilled"). A simple strategy goes a long way:

1. Count how often each bytecode register appears in the function. Instructions in loops count more, for example 10 times more per level of nesting. Any backward jump tells you where a loop starts and ends.
2. Give machine registers to those with the highest counts.
3. Give the others a stack slot, as before.

Use **callee-saved** registers: calls and helpers don't change them, so nothing has to be saved around a call. In exchange, a function must save the ones it uses in its prologue, and restore them in its epilogue. On x86-64, the registers it pushes count for the stack alignment too.

| x86-64                               | arm64                       |
|--------------------------------------|-----------------------------|
| `rbx`, `rbp`, `r12` to `r15`         | `x19` to `x28`              |

One of them holds your context pointer.

### Operating in place

Your templates now have to handle operands that can be in a register or in a slot. Try to work on the registers directly instead of copying everything to `rax` and back:

- arm64 instructions have three operands, so `add r1, r2, r3` is a single instruction.
- x86-64 instructions overwrite their first operand: if `r1`, `r2` and `r3` live in `rbx`, `r12` and `r13`, then `add r1, r2, r3` becomes `mov rbx, r12` and `add rbx, r13`. This breaks if the destination is also the second operand, because the `mov` destroys it. Watch out for `sub r1, r0, r1`!

### Tests

The tester will run a program that uses all 16 registers with calls in its loop, then random programs. Then it will count the machine instructions for one iteration of this loop:

```
loop:
  add r1, r1, r0
  xor r1, r1, r3
  sub r0, r0, r2
  jnz r0, loop
```

The budget is **8 machine instructions**. Four bytecode instructions that each load, compute and store need between 11 and 15.

### Notes

- The instruction count is exact, so this test doesn't depend on how fast your machine is.
- The entry stub already saves all the callee-saved registers, so a trap restores them for Rust, whatever the frames in between did.
