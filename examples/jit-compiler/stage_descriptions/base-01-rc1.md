Welcome to the JIT compiler challenge! You'll build a virtual machine that runs a small bytecode, first by interpreting it, then by compiling it to machine code while the program runs ("just in time").

In this stage, you'll run the smallest possible program: one that returns a constant.

### The bytecode

A **bytecode** is an instruction set for a virtual machine: simple instructions, like those of a real CPU, that are executed by a program instead of by hardware. Java, Python and WebAssembly all work this way. Most bytecodes are binary, but this one is text, so it's easy to read.

Programs are text files with one instruction per line:

```
; everything after a semicolon is a comment
func main
  const r1, 42
  ret r1
```

- `func main` starts a function called `main`, which is where programs start.
- `const r1, 42` sets register `r1` to 42.
- `ret r1` ends the function and returns the value of `r1`.

Every function has 16 **registers**, `r0` to `r15`. They're its only variables. A register holds a signed 64-bit integer, and is `0` until it's set.

Indentation doesn't matter, and there can be blank lines and comments anywhere. Operands are separated by commas.

### Tests

The tester will run your program with the `run` command:

```bash
$ ./your_program.sh run program.jasm
42
```

Your program must print the value `main` returns, in decimal, and exit with code 0. Values can be anything a signed 64-bit integer can hold, from `-9223372036854775808` to `9223372036854775807`.

### Notes

- Anything on stderr is ignored, so use `eprintln!` for debugging.
- All the programs the tester uses are valid: you don't have to report syntax errors, but good error messages will save you time later.
