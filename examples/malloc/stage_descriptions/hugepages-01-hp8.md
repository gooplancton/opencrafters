In this stage, you'll use pages that are 512 times larger.

### The reach of the TLB

Slabs put more of a program's data on each page. But if the program really uses 30 MiB of small objects in random order, that's 7,700 pages, and the TLB has space for 64. Almost every access misses, and good placement doesn't help. A real CPU has a second, slower TLB with 1,000 to 3,000 entries, but the problem is the same with a little more memory.

The solution is to make pages larger. x86-64 and arm64 CPUs also support pages of **2 MiB**. 32 entries for those cover 64 MiB instead of 128 KiB. The lookup is also shorter when there is a miss, because one level of the page tables isn't needed.

### Transparent huge pages

Linux can use huge pages for normal memory, without a special file system or root permissions. Two conditions must be met:

1. The page covers 2 MiB of addresses, and starts at a **multiple of 2 MiB**.
2. The program asked for it with `madvise`, on most systems:

```c
madvise(region, size, MADV_HUGEPAGE);
```

When the program then touches the region for the first time, the kernel provides 2 MiB at once, if it has a free piece of that size. This also replaces 512 page faults with a single one.

### Regions

Take memory from the system in regions of 2 MiB (or multiples of it), aligned to 2 MiB, and allocate your slabs from them. If you did this in the previous extension already, one call to `madvise` is all that's missing.

The price is memory: a program that needs 10 KB now uses at least 2 MiB. The limits in earlier stages leave space for a few huge pages, but don't use a separate region for each size class.

### Tests

The tester will allocate 500,000 blocks of 64 bytes, and read 500,000 times from random ones. At most 1% of the reads may miss the simulated TLB.

The simulated CPU uses a huge page if the whole 2 MiB around an address is in memory that you called `madvise` for. The tester reads this from `/proc/self/smaps`, where such mappings have the flag `hg`.

It will also show, for your information:

- how much memory the kernel really provided in huge pages. This can be 0 if they're turned off (see `/sys/kernel/mm/transparent_hugepage/enabled`), or if the system's memory is too fragmented.
- how long a step in a linked list takes on your machine, compared with libc's allocator.

### Notes

- Large blocks benefit too. Ask for huge pages if a mapping is at least 2 MiB.
- Don't change the protection of single pages in a region with `mprotect`, for example for guard pages. The kernel would split the huge page.
