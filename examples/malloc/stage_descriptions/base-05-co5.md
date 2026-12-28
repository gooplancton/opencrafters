In this stage, you'll do the opposite of splitting: merge free blocks that lie next to each other.

### The problem

A program allocates 400,000 small blocks and frees them all. Everything is free now, but in 400,000 small pieces. If it then asks for 200,000 bytes, none of them is large enough, and you need more memory from the system. This is **external fragmentation**: there's enough free memory, but not in one piece.

### Finding the neighbors

When a block is freed, look at the blocks before and after it. If one is free, take it out of the free list, and make one large block.

The next block is easy to find: its header is at the address of this header plus the size of the block. For the previous one you'd have to know where it starts. Donald Knuth's trick is called **boundary tags**: store the size of a block at its end too, or, which is the same place, in the header of the next block:

```
[ size of previous | size, used? | data ... ][ size of previous | size, used? | data ... ]
```

Now both neighbors are one subtraction or addition away. This fits in the 16 bytes that your header takes anyway.

You also need to know if a neighbor is free. Sizes are multiples of 16, so the lowest 4 bits of a size are always 0. Allocators use them for flags.

### Taking a block out of the middle

To merge with a neighbor, you must remove it from the free list, wherever it is. With a **doubly linked list** this takes a few instructions. With a singly linked list you'd have to search, and freeing 400,000 blocks would take minutes.

### The ends of a chunk

The first block of a chunk has no previous neighbor, and the last one has no next. Put a header without data at the end of each chunk, and mark it as used. Then `free` never merges past the end, without a special case.

### Tests

The tester will use 400,000 blocks of 64 bytes, free them, and then allocate 120 blocks of 200,000 bytes. Memory use may grow by at most 46 MiB in total. It will free the small blocks:

- from the first to the last, so that you must merge with the previous block,
- from the last to the first, so that you must merge with the next one,
- in random order, where you often need both.

### Notes

- Blocks of 200,000 bytes must fit in your chunks. With chunks of 64 KiB, merged blocks can't become large enough. 1 MiB or more works.
- Merge in both directions in every call to `free`. Then two free blocks are never neighbors, and you don't have to look further than one block.
