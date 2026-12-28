In this stage, you'll remove the headers of small blocks.

### Cache lines

The CPU moves memory in **cache lines** of 64 bytes. When a program reads one byte, it gets all 64. If the neighbors are useful too, they come for free.

Four blocks of 16 bytes fit in a line. With a header of 16 bytes each, it's only two. Half of the cache is filled with sizes that the program never looks at:

```
with headers:     [ header | block | header | block ]
without:          [ block  | block | block  | block ]
```

Blocks of 64 bytes suffer too. With a header, they start in the middle of a line, so each one is on two lines.

### Finding the slab without a header

All blocks in a slab have the same size, so it's enough to store it once per slab. `free` only needs to get from a block's address to its slab.

If the address of a slab is a multiple of its size, a bit mask does this:

```c
struct slab *slab = (struct slab *)((uintptr_t)ptr & ~(uintptr_t)(SLAB_SIZE - 1));
```

This is one instruction, and it doesn't read any memory. `mmap` only aligns to 4 KiB, but you can ask for more than you need, and unmap what's before and after the aligned part.

You can put the bookkeeping at the start of each slab. Or take larger **regions**, for example 2 MiB, divide each one into 32 slabs, and put the bookkeeping of all of them at the start of the region. The second design will help in the huge pages extension.

### Large blocks

`free` gets blocks of all kinds, and has to tell them apart **before** it reads anything that only some of them have. If every block, large or small, is in an aligned region that starts with a description of what's inside, the mask always works. Be careful with blocks that have a large alignment: the address of a block aligned to 2 MiB *is* a multiple of 2 MiB, so the mask gives you the block itself.

### Tests

The tester will allocate 100,000 blocks of each of these sizes, and count the cache lines they are on:

| Size | Limit   | Without any waste |
|------|---------|-------------------|
| 16   | 26,500  | 25,000            |
| 32   | 53,000  | 50,000            |
| 48   | 80,000  | 75,000            |
| 64   | 103,000 | 100,000           |

### Notes

- A free slot can still hold a list pointer: nobody uses it.
- For blocks of 64 bytes, the first slot must start on a cache line.
- An aligned block doesn't have to start at the beginning of its slot. If `free` computes the slot with `(ptr - first_slot) / slot_size`, it accepts any address inside of the slot. Then `aligned_alloc(64, 100)` can take a larger slot, and return the first good address in it.
