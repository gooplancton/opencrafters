In this stage, you'll make compiled code trap exactly when the interpreter does. This completes your compiler.

### Checking

Compiled code has to check for problems before the CPU runs into them:

- **Division by zero**: compare the divisor with 0. On x86-64, `idiv` would kill your program with `SIGFPE`. On arm64, `sdiv` quietly returns 0.
- **Bounds**: compare the index with the size of the memory, as **unsigned** numbers.
- **Stack overflow**: count the calls that haven't returned, in a field of your context.

| Architecture | Code                                       | Instruction                                          |
|--------------|--------------------------------------------|------------------------------------------------------|
| x86-64       | `48 85 c9`                                 | `test rcx, rcx`                                      |
| x86-64       | `49 3b 87` + 32-bit offset                 | `cmp rax, [r15 + offset]`                            |
| x86-64       | `0f 83` rel32                              | `jae`: jumps if greater or equal, unsigned           |
| x86-64       | `0f 87` rel32                              | `ja`: jumps if greater, unsigned                     |
| x86-64       | `49 81 87` + 32-bit offset + 32-bit number | `add qword [r15 + offset], number` (`af` is `sub`, `bf` is `cmp`) |
| arm64        | `0x54000002 \| imm19 << 5`                 | `b.hs`: jumps if greater or equal, unsigned          |
| arm64        | `0x54000008 \| imm19 << 5`                 | `b.hi`: jumps if greater, unsigned                   |

### Getting out

A trap can happen thousands of calls deep, and all of those functions must stop. You could return an error from every function and check it after every call, as the interpreter does. There's a trick that costs nothing until something goes wrong:

1. In the entry stub, after saving the callee-saved registers, store the **stack pointer** in the context.
2. To trap, store a code in the context, load the saved stack pointer, and jump to the end of the entry stub.

All the frames in between vanish at once. The end of the stub finds the registers it saved, restores them, and returns to Rust as if `main` had finished. Rust then looks at the trap code in the context.

This is what C's `longjmp` does. It's only safe if none of the frames you skip belong to Rust code that needs to clean up. Here, they're all yours.

On arm64, `mov sp, x9` is `0x9100013f`, and `mov x9, sp` is `0x910003e9`.

### Tests

```bash
$ ./your_program.sh jit divide.jasm 5 0
trap: division by zero
$ echo $?
1
```

The tester will check that:

- each kind of trap works, with the same message, exit code and output as in the interpreter,
- 10,000 functions can run at the same time, but not 10,001,
- random programs trap when they should, and only then.

### Notes

- Checks are common, traps are rare: keep the code for a trap out of the way, at the end, and jump to it. One copy of it for each kind of trap is enough.
- Every return must decrease the call count.
- Your frames for 10,000 calls must fit in the 8 MB stack. That's more than 800 bytes each, so they do.
