In this stage, you'll make sure your hot path never page faults.

### Minor page faults

Locked memory can't be swapped out, but memory still has to be mapped the first time it's touched. When your code touches a page for the first time, such as fresh heap from a growing `Vec`, a new allocation, or a deeper stack frame, the CPU traps into the kernel to map it. That's a **minor page fault**: about a microsecond each, at unpredictable moments.

Fast engines do all of that work before trading starts:

- **Preallocate** everything: fixed-size arrays or pools for symbols and orders, with no `HashMap` or `Vec` that grows while trading. (Order IDs are sequential, so a ring buffer indexed by `id % N` works well.)
- **Touch** it all once at startup, so every page is mapped. `mlockall(MCL_CURRENT)` also populates current mappings.
- **Prefault the stack**: write to a large stack buffer once at startup, so deep calls later don't hit fresh stack pages.
- Keep formatting and logging off the hot path.

### Tests

After a warm-up, the tester sends 20,000 packets, one every 25µs, and expects an order for each. It reads your process's minor fault counter (field 10 of `/proc/<pid>/stat`) before and after. To pass, there must be at most 32 new faults.

### Notes

- If your program already removes finished orders, its collections may stop growing during the warm-up, and you may pass right away. Preallocate anyway: a collection that can grow may do so at the worst possible moment.
- Keep reading packets quickly. If they pile up, the socket's buffer overflows and the kernel drops some, so their orders will be missing.
- `perf stat -e minor-faults -p <pid>` or `/proc/<pid>/stat` lets you watch the counter yourself.
