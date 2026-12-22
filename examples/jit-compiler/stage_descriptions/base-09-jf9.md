In this stage, you'll compile functions that call each other.

### Call instructions

| Architecture | Code                    | Effect                                                                          |
|--------------|-------------------------|---------------------------------------------------------------------------------|
| x86-64       | `e8` rel32              | `call`: pushes the return address on the stack, and jumps                       |
| x86-64       | `c3`                    | `ret`: pops the return address, and jumps to it                                 |
| arm64        | `0x94000000 \| imm26`   | `bl`: puts the return address in `x30`, and jumps                               |
| arm64        | `0xd65f03c0`            | `ret`: jumps to the address in `x30`                                            |

The distances work like those of `jmp` and `b`, and need patching in the same way: put all the functions in one block of memory, and record where each one starts.

On arm64, a second `bl` overwrites `x30`. A function that calls another one must save it on the stack in its prologue, and restore it in its epilogue.

### Calling conventions

Your functions need an agreement about who puts what where. You can invent your own, but the platform's is a good one: arguments in `rdi`, `rsi`, `rdx`, `rcx` or `x0` to `x3`, and the result in `rax` or `x0`.

A calling convention also splits the registers in two groups:

| Group                                                       | x86-64                                                  | arm64            |
|-------------------------------------------------------------|---------------------------------------------------------|------------------|
| **caller-saved**: a call can change them                    | `rax`, `rcx`, `rdx`, `rsi`, `rdi`, `r8` to `r11`        | `x0` to `x17`    |
| **callee-saved**: a function must restore them if it uses them | `rbx`, `rbp`, `r12` to `r15`                         | `x19` to `x28`, and `x29`, `x30` |

The part of the stack that belongs to one call of a function is its **stack frame**. Every call gets a new one, so recursion just works.

If every bytecode register lives in a stack slot, a call can't overwrite them, because the callee has its own slots. That's the reason to start with a template compiler.

### Tests

```bash
$ ./your_program.sh jit fib.jasm 10
55
```

The tester will run the same programs as in the interpreter stage, random ones, and one that computes the 70th Fibonacci number, to see that calls stay in generated code.

### Notes

- A function's registers start at 0, including those of missing arguments: either the caller passes zeros, or the callee knows how many arguments it got.
- Don't leave registers with the caller's values just because the test programs look like they don't care: random programs do.
- Never use `x18` on arm64. Some platforms reserve it.
