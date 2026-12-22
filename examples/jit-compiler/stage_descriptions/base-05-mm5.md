In this stage, you'll complete the bytecode with memory, printing, and errors.

### Memory

```
memory 100

func main
  const r1, 7
  store r1, r0
  load r2, r1
  print r2
  ret r2
```

`memory 100` at the top of a program gives it 100 cells of memory, numbered from 0. Each cell holds a 64-bit integer and starts at 0. All functions share them. Without a `memory` line, a program has no memory at all.

| Instruction      | Effect                                        |
|------------------|-----------------------------------------------|
| `load rd, ra`    | `rd` = the cell at index `a`                  |
| `store ra, rb`   | the cell at index `a` = `b`                   |
| `print ra`       | prints `a` in decimal, on a line of its own   |

The value `main` returns is still printed at the end, after everything else.

### Traps

A **trap** stops the whole program, however many calls deep it is:

| Message                            | When                                                         |
|------------------------------------|--------------------------------------------------------------|
| `trap: division by zero`           | `div` or `rem` by 0                                          |
| `trap: memory access out of bounds`| `load` or `store` at a negative index, or one that's too big |
| `trap: stack overflow`             | a `call` while 10,000 functions are already running          |

The limit for calls counts every function that hasn't returned yet, including `main`: 10,000 at the same time are fine, one more is a stack overflow.

### Tests

```bash
$ ./your_program.sh run divide.jasm 5 0
trap: division by zero
$ echo $?
1
```

When a program traps, your program must print the message to **stderr** and exit with code **1**. Everything printed before the trap must still be on stdout, and there's no result for `main`.

A division by zero traps even if nothing uses its result.

### Notes

- Writing to stdout for every `print` is slow. If you use a `BufWriter`, remember to flush it before `process::exit`, which doesn't run destructors.
- A negative index converted to `u64` becomes a huge number, so a single unsigned comparison catches both kinds of bad indexes.
- Your interpreter is now complete. Make sure you like it: it's the reference your compiler will be compared with.
