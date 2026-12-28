In this stage, you'll use memory again after the program frees it.

### Headers

`free(ptr)` only gets an address. To use the block again, you need to know its size, so you have to store it somewhere. The classic place is right before the block, in a **header**:

```
[ header: size | the program's 100 bytes ... ][ header | ... ]
               ^ malloc returned this address
```

`malloc` reserves some extra bytes, writes the size there, and returns the address after them. `free` goes back by the size of the header. Because the returned address must be a multiple of 16, a header usually takes 16 bytes, even if you need only 8 of them.

### Free lists

A free block isn't used by anyone, so you can store data in it. Put a pointer to the next free block there, and you have a linked list that needs no memory of its own:

```
first_free -> [ header | next ]  ->  [ header | next ]  ->  NULL
```

- `free` puts the block at the start of the list.
- `malloc` walks through the list, and takes the first block that is large enough. Only if there is none, it takes new memory from the chunk.

### Large numbers

The size plus the header can be more than fits in a `size_t`. `malloc(SIZE_MAX)` then looks like a request for a few bytes, and the program writes far past the end of its block. Check for this before you add: no block can be larger than `PTRDIFF_MAX`.

### Tests

The tester will check that:

- `free(NULL)` does nothing,
- memory use grows by at most 8 MiB in 1,000,000 rounds of `malloc(100)` and `free`,
- 1,000 blocks of three sizes keep their contents while random ones are replaced 500,000 times, and memory use grows by at most 8 MiB,
- `malloc(SIZE_MAX)` and similar sizes return `NULL`, with `errno` set to `ENOMEM`.

### Notes

- A block must be large enough to hold your list pointer when it's free.
- If a program writes past the end of a block, it destroys the next header. Your allocator can then crash much later, in a different call. Keep this in mind when you debug: the bug may be in your own size computation.
