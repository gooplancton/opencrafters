In this stage, you'll put many blocks into one page.

### The problem

Your allocator uses at least one page and one system call for each block. 100,000 blocks of 32 bytes hold 3 MB of data, but take 400 MB of memory.

### Bump allocation

Ask the system for a large **chunk**, for example 4 MiB, and cut blocks from it. You only need to remember where the unused part starts and ends:

```
chunk: [ block | block | block |            unused             ]
                               ^ cursor                        ^ end
```

For each `malloc`:

1. Round the size up to a multiple of 16, so that the next block is aligned too.
2. If the block fits, return the cursor, and move it forward by the size.
3. If it doesn't fit, get a new chunk first.

This is called **bump allocation**. It's as fast as allocation can be, and you'll come back to it in the arenas extension.

### Tests

The tester will check that:

- memory use grows by at most 8 MiB for 100,000 blocks of 32 bytes,
- 20,000 blocks of random sizes, with a few of 5 MiB among them, keep their contents,
- 10,000 calls to `malloc(32)` make at most 50 system calls.

### Notes

- A request can be larger than your chunk size.
- Memory from `mmap` doesn't use physical memory until the program writes to it. The kernel then adds each page when it's touched for the first time (a **page fault**). A chunk of 4 MiB with one small block costs 4 KiB.
- `free` still does nothing.
