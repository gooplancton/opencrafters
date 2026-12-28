In this stage, you'll return unused memory to the operating system.

### When

After a peak, your allocator may have hundreds of empty regions. Other processes could use this memory. But giving it back has a price: the system calls, and then a page fault for each page when the program needs memory again. The kernel also has to fill new pages with zeros, 2 MiB at a time with huge pages.

Many programs allocate and free the same few megabytes again and again. If you return every region as soon as it's empty, they spend their time in the kernel. So keep a few empty regions, and return only what's above that.

### What

You can return memory in two ways:

- `munmap(region, size)` removes the mapping.
- `madvise(region, size, MADV_DONTNEED)` keeps the addresses, but takes away the physical memory. The next access gets new pages, filled with zeros.

Both work on any 4 KiB page, but be careful with huge ones. If you return a part of a huge page, the kernel splits it into 512 small ones. You get back a few kilobytes, and the rest of the data loses the fast translation. Only return **whole** huge pages.

This is why the previous stage is important. Without it, there wouldn't be many empty regions.

### Tests

The tester will check that:

- after 600,000 blocks of 200 to 400 bytes were allocated and freed in random order, memory use is at most 32 MiB higher than before,
- `munmap` and `madvise` calls during these frees are for whole, aligned huge pages,
- a program that allocates and frees 3.7 MiB of small blocks 100 times makes at most 50 system calls.

### Notes

- Real allocators often use time. jemalloc returns memory gradually over about 10 seconds. TCMalloc has a background thread. They need fewer page faults if a program's peaks come regularly.
