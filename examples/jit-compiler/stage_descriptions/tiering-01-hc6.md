In this stage, you'll add a `tiered` command, which starts programs in the interpreter, and only compiles the functions that are worth it.

### Why not compile everything?

Compiling takes time, and most code only runs a few times. JavaScript engines, the JVM and LuaJIT all start by interpreting, and count how often things happen. When something gets **hot**, they compile it.

### Counting calls

Count how many times each function gets called. **On its 1,000th call**, compile it, and run that call and all later ones in compiled code. Functions that are called less than 1,000 times must not be compiled because of their own calls.

Now interpreted and compiled code have to work together:

- **The interpreter calls compiled code**: your entry stub needs to pass the arguments.
- **Compiled code calls a function that isn't compiled**: the simplest solution is to avoid it. When a function gets hot, compile it together with everything it can call, directly or indirectly.
- **The state is shared**: memory, output and the number of running functions belong to the program, whoever runs it.

A trap in compiled code goes back to the entry stub, and from there to the interpreter, which then stops as if the `call` instruction itself had trapped.

### Tests

```bash
$ ./your_program.sh tiered fib.jasm 20
6765
```

The tester will check that:

- programs give the same results as before, including random ones that call a function 1,200 times,
- traps work in functions that got compiled,
- 10,000 functions can run at the same time but not 10,001, even if some are interpreted and others compiled,
- a program whose function is called 900 times never makes any memory executable,
- a program with a hot function spends most of its time in generated code.

### Notes

- Keep `run` and `jit` working as they do now: the tests of earlier stages still use them.
- Don't let the counters slow down `run`. A `const` generic parameter on the interpreter makes the compiler remove them.
- Compiled code must stay mapped for as long as it can be called.
