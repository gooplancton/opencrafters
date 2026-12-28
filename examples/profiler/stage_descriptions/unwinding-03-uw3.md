In this stage, you'll walk the stack of any program.

### One step

You know the program counter, the stack pointer and the frame pointer of a frame. To get those of its caller:

1. Find the module, convert the address, and get the row from `.eh_frame`.
2. Compute the CFA from the stack pointer or the frame pointer.
3. Read the return address from memory at the place that the row says.
4. If the row says that the frame pointer was saved, read it too. Otherwise it's unchanged.
5. The caller's stack pointer is the CFA.

Repeat this with the new values. For callers, look up the **return address minus 1**, for symbols as well as for rows.

Step 4 is easy to forget. Your function may not need the frame pointer, but one of its callers might. Functions with a variable amount of data on the stack can't use the stack pointer for their CFA, for example.

### Special cases

- **The return address is `undefined`**: this is the outermost function, stop here.
- **arm64**: a call puts the return address into a register, `x30`. A function that calls no others doesn't have to save it. So for the first frame, the rule can be `same`, and the return address is in `x30`. In all other frames, it must be in memory.
- **There's no row, or it's an expression**: follow the frame pointer, as before. If this fails too, stop.
- The CFA must be larger than the stack pointer in each step. This keeps you from walking in circles.

### The command

There's no new command: `stacks` now works for programs without frame pointers.

### Tests

The tester will profile a program that was compiled with `-O2 -fomit-frame-pointer`. It has a function with an array of variable size. It also calls `qsort` in the C library, which calls back a function of the program: you have to get through the library's frames to see who called it.

Library functions in the stack don't matter, whether they have a name or `??`.

### Notes

- `perf` can't use this method in the kernel, which is why `perf record --call-graph dwarf` copies 8 KB of the stack for each sample, and unwinds later. This is slow and takes a lot of space. It's the reason why Fedora and Ubuntu went back to compiling their packages with frame pointers.
- Running the instructions for each frame takes time, and the program is stopped while you do it. You can remember the row for each address.
