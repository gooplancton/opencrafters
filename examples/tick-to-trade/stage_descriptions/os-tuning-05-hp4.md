In this stage, you'll back your engine's state with **huge pages**.

### The TLB

Every memory access translates a virtual address to a physical one. The CPU caches recent translations in the **TLB**, which only holds a few thousand entries. With regular 4 KB pages, a few MB of state spread across symbols and orders means TLB misses, and each miss is a page table walk of up to four memory accesses.

A **huge page** maps 2 MB with a single TLB entry: 512 times the reach.

### Transparent huge pages

Linux can back memory with huge pages automatically (transparent huge pages, THP). Most systems set THP to `madvise` mode, where you opt in per mapping:

1. Map a region aligned to 2 MB (for example `mmap` a bit more than you need and round the start up).
2. Call `madvise(addr, len, MADV_HUGEPAGE)`.
3. Touch it, so the kernel allocates the huge pages up front.

Then put your hot state (reference prices, positions, open orders) in that region.

The alternative, `MAP_HUGETLB`, uses a pool of huge pages reserved in advance by the administrator (`vm.nr_hugepages`): guaranteed, but it needs system configuration.

### Tests

The tester checks `AnonHugePages` in `/proc/<pid>/smaps_rollup`: at least one 2 MB huge page must back your program's memory.

If transparent huge pages are disabled on your Docker host, the tester will say so. With Colima, enable them with `colima ssh`, then `echo madvise | sudo tee /sys/kernel/mm/transparent_hugepage/enabled`.

Congratulations: that's the end of the challenge. Your engine busy polls on a dedicated, real-time CPU, with locked memory on huge pages, and never page faults while trading.
