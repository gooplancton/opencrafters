In this stage, you'll add arithmetic, bitwise operations and comparisons.

### Instructions

`d` is the destination register, `a` and `b` are the operands. They can all be the same register.

| Instruction        | Result                                           |
|--------------------|--------------------------------------------------|
| `mov rd, ra`       | `a`                                              |
| `add rd, ra, rb`   | `a + b`                                          |
| `sub rd, ra, rb`   | `a - b`                                          |
| `mul rd, ra, rb`   | `a * b`                                          |
| `div rd, ra, rb`   | `a / b`, rounded toward zero                     |
| `rem rd, ra, rb`   | the remainder of `a / b`, with the sign of `a`   |
| `and rd, ra, rb`   | bitwise and                                      |
| `or rd, ra, rb`    | bitwise or                                       |
| `xor rd, ra, rb`   | bitwise exclusive or                             |
| `shl rd, ra, rb`   | `a` shifted left by `b`                          |
| `shr rd, ra, rb`   | `a` shifted right by `b`, copying the sign bit   |
| `eq rd, ra, rb`    | 1 if `a == b`, else 0                            |
| `ne rd, ra, rb`    | 1 if `a != b`, else 0                            |
| `lt rd, ra, rb`    | 1 if `a < b`, else 0                             |
| `le rd, ra, rb`    | 1 if `a <= b`, else 0                            |

The details matter, because your compiler will have to match them exactly:

- Results **wrap around** to 64 bits. Adding 1 to the largest integer gives the smallest one.
- So does the one division that overflows: `-9223372036854775808 / -1` is `-9223372036854775808`, with a remainder of 0.
- Only the **low 6 bits** of a shift count are used: shifting by 65 is the same as shifting by 1, and shifting by -62 the same as shifting by 2.
- Comparisons are signed.

Nothing divides by zero in this stage.

### Arguments

Integers after the program's path are the arguments of `main`. They're in `r0`, `r1`, `r2` and `r3` when it starts. There are at most four.

### Tests

```
func main
  add r2, r0, r1
  ret r2
```

```bash
$ ./your_program.sh run add.jasm 40 2
42
```

The tester will check every instruction, then run random programs. When one of them fails, the tester removes everything that isn't needed for the bug to show, and prints what's left.

### Notes

- Rust's operators panic on overflow in debug builds. Look at `i64`'s `wrapping_*` methods, including `wrapping_div`, `wrapping_shl` and `wrapping_shr`.
- Parse the whole program into a `Vec` of instructions (an `enum` works well) before you run it. The compiler will start from the same representation.
