In this stage, you'll add jumps, which is all it takes to write loops.

### Labels and jumps

A name followed by a colon is a **label**: it marks a position in the function.

```
; adds the numbers from 1 to r0
func main
  const r1, 0
loop:
  jz r0, done
  add r1, r1, r0
  const r2, 1
  sub r0, r0, r2
  jmp loop
done:
  ret r1
```

| Instruction       | Effect                               |
|-------------------|--------------------------------------|
| `jmp label`       | continue at `label`                  |
| `jz ra, label`    | continue at `label` if `a` is 0      |
| `jnz ra, label`   | continue at `label` if `a` isn't 0   |

Jumps can go backward or forward. A label is only visible in its own function, so two functions can use the same name.

### Tests

```bash
$ ./your_program.sh run triangle.jasm 10
55
```

The tester will run a few classic loops (triangle numbers, the Collatz sequence, counting primes), then random programs.

### Notes

- When you parse `jz r0, done`, you haven't seen `done:` yet. You can find all the labels in a first pass, or fill in the targets at the end. You'll meet the same problem again with machine code.
- Resolve labels to instruction indexes before running the program: looking up names in a loop is slow.
