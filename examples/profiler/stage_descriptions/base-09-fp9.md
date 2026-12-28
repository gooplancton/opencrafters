In this stage, you'll find out who called the function.

A profile that says "40% in `memcpy`" isn't very useful, since a program calls it in a hundred places. You need the complete **call stack**: `main` called `load`, which called `parse`, which called `memcpy`.

### Frame pointers

Every function that is running has a **frame** on the stack: its local variables, and the address to return to. The stack grows towards lower addresses.

If a program is compiled with `-fno-omit-frame-pointer`, each function saves the caller's frame pointer, and then points the register to that place. So all frames form a linked list:

```
fp ──► [ caller's fp ] ──► [ its caller's fp ] ──► ...
       [ return address ]  [ return address ]
```

|                 | x86-64                    | arm64                     |
|-----------------|---------------------------|---------------------------|
| Frame pointer   | `rbp`                     | `x29` (`regs[29]`)        |
| Stack pointer   | `rsp`                     | `sp`                      |
| Caller's fp     | at `fp`                   | at `fp`                   |
| Return address  | at `fp + 8`               | at `fp + 8`               |

Read the two values, note the return address, and continue with the caller's frame pointer.

You need the memory of another process. `process_vm_readv` copies any range with one system call, and works while the process is stopped. Read a few kilobytes at once, not 8 bytes at a time.

### Where the call was

A return address points to the instruction **after** the call. Some functions never return, such as `exit` or `abort`. If a function ends with such a call, the return address is past its end, and belongs to whatever comes next in memory. Subtract 1 from return addresses before you resolve them. Don't do this for the program counter itself.

### When to stop

The C library is usually compiled without frame pointers. In a function that called `main`, the register can hold anything. Stop if:

- the frame pointer is below the stack pointer, isn't a multiple of 8, or doesn't increase from frame to frame,
- you can't read the memory, or the return address isn't in any code,
- there are too many frames. 1,024 is a good limit.

### The command

`stacks` writes each different stack once, with the outermost function first, and its number of samples. This is called the **folded** format, and many tools can read it. Sort the lines by the stack.

```bash
$ ./your_program.sh stacks -o profile.txt -- ./program
$ cat profile.txt
main;load 12
main;load;parse 97
main;load;parse;read_token 214
```

### Tests

The tester will profile a program with several paths to the same function, a thread, and a function that ends with a call that never returns. Then it will profile a program with several hundred nested calls.

Frames above `main` don't matter: you can leave them out, or print whatever you find, such as `_start` or `??`.

### Notes

- If you stop a program in the first instruction of a function, the frame isn't complete yet, and you miss one caller. That's rare enough to accept it here.
- Even with this option, GCC often gives no frame to small functions that don't use the stack. Then their caller is missing. The tester's programs avoid this, and the extension about unwinding solves it.
- On arm64, the upper bits of a return address can hold a signature (pointer authentication). Keep only the lower 48 bits.
