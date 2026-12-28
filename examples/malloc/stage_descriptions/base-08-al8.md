In this stage, you'll return blocks at addresses that are multiples of larger numbers than 16.

### Why programs need this

AVX-512 instructions work best on addresses that are multiples of 64. Reading files without the kernel's cache (`O_DIRECT`) needs multiples of 512 or 4096. These functions exist for it:

| Function                                      | Notes                                                                 |
|-----------------------------------------------|-----------------------------------------------------------------------|
| `void *aligned_alloc(size_t align, size_t size)` | `align` must be a power of two                                     |
| `void *memalign(size_t align, size_t size)`   | an older name for the same                                            |
| `int posix_memalign(void **out, size_t align, size_t size)` | returns an error number instead of setting `errno`, and stores the address in `*out` |
| `size_t malloc_usable_size(void *ptr)`        | the number of bytes the program can use, which may be more than it asked for |

`posix_memalign` returns 0 on success, `ENOMEM` if there isn't enough memory, and `EINVAL` if `align` isn't a power of two and a multiple of 8. On an error, it doesn't change `*out`.

`malloc_usable_size` isn't part of the C standard, but many programs use it. It returns 0 for `NULL`.

### Finding an aligned address

Allocate a larger block: `align` bytes more, plus the smallest block you can have. Somewhere in there is an address that is a multiple of `align`, with enough space before it to turn the part in front into a free block:

```
[ header | front part, free ][ header | aligned block ][ header | rest, free ]
                                      ^ multiple of align
```

The aligned block has a normal header, so `free` and `realloc` work without changes.

To round `x` up to a multiple of a power of two: `(x + align - 1) & ~(align - 1)`.

### Tests

The tester will check that:

- blocks with alignments from 16 bytes to 4 MiB are aligned, don't overlap, and can be resized and freed,
- memory use grows by at most 40 MiB while this happens 40,000 times,
- `posix_memalign` returns `EINVAL` for 0, 3, 4, 24 and 100, and leaves the pointer alone,
- programs can write to all bytes that `malloc_usable_size` reports.

### Notes

- `realloc` doesn't have to keep a large alignment. 16 is enough.
