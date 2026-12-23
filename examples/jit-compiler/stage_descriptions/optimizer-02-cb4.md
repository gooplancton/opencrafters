In this stage, you'll compile a comparison and the jump that follows it as one step.

### The problem

Loops usually end like this:

```
  lt r4, r1, r0
  jnz r4, loop
```

Your compiler turns the first instruction into a comparison that stores 0 or 1 in `r4`, and the second one into another comparison, of `r4` with 0:

```
cmp   r12, rbx
setl  al
movzx r13, al
test  r13, r13
jne   loop
```

The CPU knew where to go after the first `cmp`. All it takes is:

```
cmp   r12, rbx
jl    loop
```

| Condition | x86-64           | arm64: `0x54000000 \| imm19 << 5 \| cond` |
|-----------|------------------|-------------------------------------------|
| `==`      | `0f 84` `je`     | 0 (`eq`)                                  |
| `!=`      | `0f 85` `jne`    | 1 (`ne`)                                  |
| `<`       | `0f 8c` `jl`     | 11 (`lt`)                                 |
| `>=`      | `0f 8d` `jge`    | 10 (`ge`)                                 |
| `<=`      | `0f 8e` `jle`    | 13 (`le`)                                 |
| `>`       | `0f 8f` `jg`     | 12 (`gt`)                                 |

`jnz` jumps if the condition holds, `jz` if it doesn't.

### When is it safe?

This is where most optimizers go wrong. Think about these cases:

- **`r4` is used again later.** Then you still need its value. You can only skip storing it if no path from here reads it before writing it. A register like this is called **dead**.
- **The comparison overwrites an operand**, as in `lt r0, r0, r1`. After it, the numbers that were compared are no longer all there, so comparing them again at the jump could give a different answer.
- **Something jumps to the `jnz`** from elsewhere, with a different value in `r4`.

To know whether a register is dead, compute **liveness**: for every instruction, the set of registers whose value may still be needed.

1. Go through the function backward. The registers that are live before an instruction are those live after it, minus the one it writes, plus the ones it reads.
2. After a conditional jump, everything that's live at the next instruction **or** at its target is live.
3. Loops make this circular, so repeat until nothing changes.

With 16 registers, a set fits in a `u16`.

### Tests

The tester will check the three cases above, every comparison with both jumps, and random programs. Then it will count the machine instructions of this loop:

```
loop:
  add r1, r1, r2
  lt r4, r1, r0
  jnz r4, loop
```

The budget is **4 machine instructions**.

### Notes

- Liveness has another use: at the start of a function, only the registers that are live need to be set to 0.
- It's easiest to do this on the bytecode, before generating any code: add a "compare and branch" instruction to your own representation, and remove instructions whose result is dead. But not all of them: `div` and `load` can trap, and `call` can do anything.
