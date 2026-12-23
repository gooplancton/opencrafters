In this stage, you'll add functions that call each other, and themselves.

### Calls

```
func main
  call r1, square, r0
  ret r1

func square
  mul r0, r0, r0
  ret r0
```

`call rd, name, ra, rb, ...` calls a function with zero to four arguments, and stores what it returns in `rd`.

- Every call gets its own 16 registers. The arguments are in the callee's `r0` to `r3`, and all its other registers start at **0**, including the ones of missing arguments.
- The caller's registers don't change, except for `rd`.
- Functions can be defined in any order.

### Tests

This program, `fib.jasm`, computes Fibonacci numbers:

```
func main
  call r1, fib, r0
  ret r1

func fib
  const r1, 2
  lt r2, r0, r1
  jnz r2, base
  const r1, 1
  sub r2, r0, r1
  call r3, fib, r2
  sub r2, r2, r1
  call r4, fib, r2
  add r0, r3, r4
base:
  ret r0
```

```bash
$ ./your_program.sh run fib.jasm 10
55
```

The tester will check recursion, functions that call each other, missing arguments, and programs with 5,000 nested calls. It will also run random programs.

### Notes

- A Rust function that calls itself for every `call` is the simplest design. It's fine for the depths used here if you keep its stack frame small: store the registers in an `[i64; 16]`.
