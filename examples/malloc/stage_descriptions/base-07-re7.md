In this stage, you'll implement `realloc`, which changes the size of a block.

### realloc

```c
void *realloc(void *ptr, size_t size);
```

- It returns a block of the new size with the same contents, up to the smaller of both sizes. The address may be a different one. In this case, the old block is freed.
- `realloc(NULL, size)` is the same as `malloc(size)`.
- If there isn't enough memory, it returns `NULL`, and the old block stays as it was.

The simple version calls `malloc`, copies the data, and frees the old block.

### Growing in place

Programs often grow an array step by step. If every step copies everything, adding *n* elements takes time proportional to *n*². You can often avoid copying:

- The block may already be large enough, because you rounded its size up.
- If the **next** block is free and large enough, take it, and split off what you don't need.

If the program makes a block smaller, split off the end, and free it.

### Tests

The tester will check that:

- blocks keep their contents when they grow and shrink,
- the old block is still intact when `realloc` fails,
- memory use grows by at most 16 MiB while 300 blocks are resized 100,000 times,
- a block that grows from 16 to 100,000 bytes in steps of 16 moves at most 200 times.

### Notes

- Copy the smaller of both sizes. If you copy the new size when a block grows, you read past the end of the old one.
