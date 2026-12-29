In this stage, you'll change how your allocator divides memory: blocks of the same size will live together.

Until now, you made `malloc` itself fast. But a program calls `malloc` once for a block, and may then use the block thousands of times. **Where** the block is matters more than how quickly you found it. This extension is about good places.

### The TLB

Programs use virtual addresses. For every access, the CPU needs to know which physical page belongs to a virtual one. Looking this up in the page tables can take four memory accesses, so the CPU remembers recent results in a small cache, the **translation lookaside buffer** (TLB). A typical one has 64 entries for 4 KiB pages. That covers just 256 KiB.

If a program walks through a list whose nodes are on 64 pages or fewer, translations are nearly free. If each node is on a different page, there's a TLB miss at every step.

### The problem

Many programs create objects of different kinds together: a small node, a name, a buffer. Your allocator places them next to each other, in the order of the calls:

```
[ node | 2000 bytes ][ node | 2000 bytes ][ node | 2000 bytes ] ...
```

When the program walks through the nodes, only two of them are on each page.

### Slabs

Divide memory into **slabs**, for example of 64 KiB. All blocks in a slab have the same size, so it's an array of **slots**:

```
slab for 48 bytes:    [ node | node | node | node | node | node | ... ]
slab for 2048 bytes:  [ 2000 bytes         | 2000 bytes         | ... ]
```

Now 85 nodes are on a page. Slabs have more advantages: there's nothing to split or merge, and `malloc` and `free` become very simple.

Round each request up to a size class. With 16, 32, 48 ... 128, and then four classes per power of two (160, 192, 224, 256, 320 ...), blocks are at most 25% larger than needed.

What about splitting and merging? The earlier tests still have to pass, so memory must be able to move between sizes. When all slots of a slab are free, the **whole slab** can be used for another size. You can keep the code you have, and use it to allocate the slabs. Medium blocks, that are too large to fit several times in a slab, can come from there too.

### How the tester measures this

The tester can't read your CPU's counters in a container, and results would be different on every machine. Instead, it **simulates** a CPU. It takes the addresses that `malloc` returned, plays through a program's accesses, and counts the misses. The simulated CPU has:

| Part            | Size                                                              |
|-----------------|-------------------------------------------------------------------|
| L1 data cache   | 32 KiB: 64 sets with 8 lines of 64 bytes                          |
| TLB             | 64 entries for 4 KiB pages, and 32 entries for 2 MiB pages        |

Both replace the entry that wasn't used for the longest time. This is close to a real CPU.

### Tests

The tester will build a linked list with 2,000 nodes of 48 bytes, and allocate a block of 2,000 bytes after each node. Then it will walk through the list 10 times. The limit is **200 TLB misses** in 20,000 steps.

### Notes

- Before you start, read the next stage too. It removes the headers, and that's easier if you plan for it now.
- `free` needs to find the slab of a block. For now, the header can point to it.
- Below the test results, the web app plays such a list through the simulated CPU. Each square is a place in the cache or the TLB, and the rows of small squares are the reads in order. Watch the TLB: orange means that the CPU needed a page again after it had been pushed out.
