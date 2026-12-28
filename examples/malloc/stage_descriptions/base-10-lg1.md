In this stage, you'll give the memory of large blocks back to the operating system.

### The problem

When a program loads a 64 MiB file, processes it and frees the buffer, your allocator keeps the memory. It can only be used by this process, for the rest of its life.

### Their own mappings

Get large blocks directly from `mmap`, outside of your chunks. When they're freed, `munmap` returns the memory immediately. The cost is two system calls, plus the page faults when the program touches the memory. For a large block, that's little compared to the work of filling it.

glibc does this for blocks of 128 KiB or more. Choose a limit, for example 512 KiB.

A mapped block still needs a header, so that `free` knows that it's a mapped one, and how much to unmap. One of the unused bits of the size can be the flag.

### Tests

The tester will check that:

- memory use is at most 12 MiB higher than before, after blocks of 1, 2, 4 ... 64 MiB were used and freed,
- the process's address space doesn't grow when it allocates and frees 16 MiB 10,000 times.

### Notes

- `munmap` needs the address and the size of the complete mapping. With an aligned block, there can be some unused memory before the header. If you forget it, a part of every mapping stays behind.
- `realloc` and `malloc_usable_size` have to know about mapped blocks too. They have no neighbors.
- `free` shouldn't change `errno`, but `munmap` can. Programs often call `free` before they look at the error of something else.
