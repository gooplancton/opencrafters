In this last stage, you'll switch to compiled code in the middle of a function.

### The problem

This program calls `main` once. Counting calls will never make it hot, but it spends all its time in one loop:

```
func main
  const r2, 1
loop:
  add r1, r1, r0
  sub r0, r0, r2
  jnz r0, loop
  ret r1
```

The function is already running, in the interpreter, with values in its registers. You need to replace it while it runs. This is called **on-stack replacement** (OSR).

### Counting loops

Count the **backward jumps** the interpreter takes in each function, in total over all its calls. When a function reaches **10,000** of them, compile it, and continue in compiled code from the target of that jump.

### Entering in the middle

Compiled code normally starts at the beginning of a function. You need a second way in, for one specific instruction, the **loop header**:

1. The interpreter passes a pointer to its array of 16 registers.
2. A special prologue sets up the same stack frame as the normal one, but loads every register from that array into the place your register allocator chose for it.
3. It jumps to the machine code of the loop header.

From there on, it's an ordinary compiled function. When it returns, the interpreter's call is finished too, with the same result.

Your optimizer needs to cooperate. At the loop header, it can't assume anything about the values of registers. If you forget all constants at labels, you're already fine. Registers that are dead there don't have to be loaded.

### Tests

```bash
$ ./your_program.sh tiered triangle.jasm 1000000
500000500000
```

The tester will check that:

- all 16 registers survive the switch,
- it works in nested loops, and in functions called by other interpreted functions, including with traps,
- a program whose loop runs 9,000 times never makes any memory executable,
- a program with one long loop in `main` spends most of its time in generated code.

### Notes

- The compiled frame replaces the interpreted one: don't count that function twice for the stack overflow limit.
- Several loops in one function can get hot. You can compile the function once for each loop header, and keep the result in a map.

Congratulations: you've built the core of a modern language runtime!
