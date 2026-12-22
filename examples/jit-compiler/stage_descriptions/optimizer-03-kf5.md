In this stage, you'll do as much work as possible at compile time, then race your compiler against your interpreter.

### Constant propagation

The bytecode has no instruction that adds a constant to a register, so programs are full of this:

```
  const r5, 1
  sub r0, r0, r5
```

Follow the code from top to bottom, and remember which registers hold a known constant. Forget a register when something else gets written to it. At every label, forget them all: the code can get there from several places. With that information, you can:

- **use immediates**: `sub r0, r0, r5` becomes a single instruction that contains the 1.
- **fold constants**: if both operands are known, compute the result now, and compile a `const`.
- **simplify**: multiplying by 8 is a shift by 3, and adding 0 does nothing.

Finally, remove the instructions whose results are now dead, such as the `const` above, using the liveness from the previous stage.

### Immediates on x86-64

| Bytes                               | Instruction                                             |
|-------------------------------------|---------------------------------------------------------|
| `48 81` ModRM imm32                 | operation on a register or memory and a constant        |
| `48 83` ModRM imm8                  | the same, with a constant from -128 to 127              |
| `48 69` ModRM imm32                 | `imul reg, rm, constant`                                |
| `48 c1` ModRM imm8                  | shift by a constant                                     |

The `reg` field of ModRM selects the operation: 0 `add`, 1 `or`, 4 `and`, 5 `sub`, 6 `xor`, 7 `cmp`. For shifts, it's 4 `shl` and 7 `sar`.

Constants are **sign extended** from 32 bits. If a value doesn't fit in a signed 32-bit integer, load it into a register first.

### Immediates on arm64

| Word                                                                        | Instruction                       |
|-----------------------------------------------------------------------------|-----------------------------------|
| `0x91000000 \| imm12 << 10 \| n << 5 \| d`                                  | `add` a constant from 0 to 4095   |
| `0xd1000000 \| imm12 << 10 \| n << 5 \| d`                                  | `sub`                             |
| `0xf100001f \| imm12 << 10 \| n << 5`                                       | `cmp`                             |
| `0xd3400000 \| ((64 - s) & 63) << 16 \| (63 - s) << 10 \| n << 5 \| d`       | `lsl` by `s`                      |
| `0x9340fc00 \| s << 16 \| n << 5 \| d`                                      | `asr` by `s`                      |

Other constants need a register. The immediates of `and`, `orr` and `eor` have a complicated encoding: skip them.

### Tests

The tester will check that folding gives the same results as running the code, with constants of every size, including:

- overflow, and `MIN / -1`, which must not crash your compiler,
- a division by a constant 0, which must still trap, when it runs,
- constants that differ between two paths, or change in a loop.

Then it will count the machine instructions of this loop:

```
loop:
  const r2, 5
  const r3, 8
  mul r4, r2, r3
  add r1, r1, r4
  const r5, 1
  sub r0, r0, r5
  const r6, 0
  ne r7, r0, r6
  jnz r7, loop
```

The budget is **5 machine instructions**, for 9 of bytecode.

Finally, it will time a few programs: `jit` must be at least **twice as fast** as `run`. A good compiler does much better.

### Notes

- Use the interpreter's own function to fold, so both always agree.
- If the jump of a `jz` or `jnz` is decided at compile time, it becomes a `jmp`, or disappears.
- The timing test compares your compiler with your own interpreter, on the same machine, and keeps the best of several runs.
