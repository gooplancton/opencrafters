In this stage, you'll use a part of a free block, and keep the rest for later.

### The problem

Your `malloc` takes the first free block that is large enough. If the program asks for 100 bytes and gets a free block of 1,000, the other 900 bytes are lost until it frees the block. This is called **internal fragmentation**: memory that is wasted inside of blocks.

### Splitting

When a free block is larger than needed, divide it:

```
before:  [ header | 1000 bytes, free                              ]
after:   [ header | 112 bytes, used ][ header | 872 bytes, free   ]
```

The second part gets a header of its own, and goes into the free list.

Don't split if the rest would be too small to be useful. It must at least have space for a header and your list pointers.

### Tests

The tester will check two programs:

1. It uses and frees a block of 32 MiB, then allocates 30,000 blocks of 1,000 bytes. They must fit in the free block: memory use may grow by at most 42 MiB in total.
2. It uses and frees 20,000 blocks of 1,000 bytes, then allocates 150,000 blocks of 100 bytes. Memory use may grow by at most 27 MiB.

### Notes

- With splitting, you can treat a new chunk as one large free block. Then `malloc` has only one way to get memory, and the cursor from the bump allocator isn't needed anymore.
- After this test and some later ones, the web app shows a **memory map** below the results. A small extra program allocates and frees some blocks, and the map shows where they were. Each row is a page, and each square is a cache line of 64 bytes. Use the slider to go through the steps. The gaps are free memory, your headers, or space that was lost by rounding up.
