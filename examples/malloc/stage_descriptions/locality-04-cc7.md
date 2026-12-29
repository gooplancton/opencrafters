In this stage, you'll make sure that blocks don't compete for the same part of the cache.

### Cache sets

A line can't go just anywhere in the cache. An L1 cache of 32 KiB has 64 **sets** with 8 places each. Bits 6 to 11 of the address choose the set:

```
address:   | ...................... | set (6 bits) | position in the line (6 bits) |
                                    12             6                               0
```

Two addresses whose distance is a multiple of 4,096 always belong to the same set. If a program keeps using 9 of them, they don't fit into the 8 places, and push each other out all the time. The other 63 sets can be empty.

### The problem

Programs usually read the beginning of a block most often. It has the fields that describe the rest. With slots of 4,096 bytes, the beginnings of **all** blocks are in the same set. 256 lines should easily fit in a cache with 512, but only 8 can stay.

It's the same for large blocks. `mmap` returns addresses at the start of a page, so all large blocks begin at the same offset.

### Cache coloring

Start blocks at different offsets, or **colors**:

- **Slots**: add 64 bytes to sizes that are a multiple of a large power of two. With slots of 4,160 bytes, each one starts one set further. It costs 1.6% of memory. The rule behind it: if the slot size is an *odd* number of lines, 64 consecutive slots use all 64 sets.
- **Slabs**: there's often some space left at the end of a slab. Use it to start the first slot of each slab at a different line.
- **Large blocks**: move the start of each one by another multiple of 64 bytes, up to 4,032.

### Tests

The tester will allocate buffers of the same size, and read the first bytes of each one over and over. At most 10% of the reads may miss the simulated cache:

| Buffers | Size    |
|---------|---------|
| 256     | 1 KiB   |
| 256     | 4 KiB   |
| 128     | 16 KiB  |
| 64      | 256 KiB |
| 64      | 1 MiB   |

### Notes

- Blocks of 1 KiB have a milder version of the problem: their beginnings share 4 sets.
- If you change where slabs start, let consecutive slabs start far apart. A slab with 15 slots of 4,160 bytes covers 15 neighboring sets. If the next slab starts just one line later, it covers nearly the same ones.
- `aligned_alloc(4096, 4096)` must still return a multiple of 4,096.
- The web app shows this test's idea below the results. Each column is a set with its 8 places. If one column is busy and the others stay dark, your blocks compete for the same set.
