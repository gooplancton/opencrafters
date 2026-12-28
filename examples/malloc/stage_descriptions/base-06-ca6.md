In this stage, you'll implement `calloc`, which returns memory filled with zeros.

### calloc

```c
void *calloc(size_t count, size_t size);
```

It allocates space for `count` elements of `size` bytes, and sets all bytes to 0. Memory that was used before still has its old contents, and your list pointers, so you have to clear it.

### Overflow

`count * size` can overflow. On a 64-bit machine, 2<sup>32</sup> times 2<sup>32</sup> is 0. A `calloc` that doesn't check returns a tiny block to a program that expects a huge one. This has been a security hole in many allocators. {{#language_is_c}}GCC and Clang have `__builtin_mul_overflow` for this.{{/language_is_c}}{{#language_is_rust}}Rust has `checked_mul` for this.{{/language_is_rust}}

### Zeros for free

New pages from `mmap` are already zero. If you clear them anyway, you touch every page, and the kernel has to provide physical memory for all of them. `calloc(1, 256 MiB)` then takes 256 MiB and about 100 milliseconds, even if the program only uses a few bytes. A good `calloc` knows when memory is new, and doesn't write to it.

The simplest way: requests that are too large for a normal chunk get their own `mmap`. You know that those are new.

### Tests

The tester will check that:

- blocks from `calloc` are zero, also where other blocks have been before,
- `calloc(4294967296, 4294967296)` and other products that overflow return `NULL`, with `errno` set to `ENOMEM`,
- `calloc(1, 268435456)` makes memory use grow by at most 8 MiB.

### Notes

{{#language_is_c}}
- Compilers know the functions of the `malloc` family. GCC turns `malloc` followed by `memset` into a call to `calloc`, even inside of your `calloc`, which then calls itself forever. The flag `-fno-builtin` in `.codecrafters/compile.sh` turns this off.
{{/language_is_c}}
{{#language_is_rust}}
- Compilers know the functions of the `malloc` family. LLVM can turn `malloc` followed by writing zeros into a call to `calloc`, even inside of your `calloc`, which then calls itself forever. To avoid this, don't call exported functions like `malloc` from your own code. Put the work in a function with another name, such as `allocate`, that both use.
{{/language_is_rust}}
