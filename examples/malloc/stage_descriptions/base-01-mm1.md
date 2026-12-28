Welcome to the memory allocator challenge! You'll build `malloc`, `free` and their relatives. By the end of the base stages, real programs like Python and GCC will run with your allocator. The extensions then make it fast.

In this stage, you'll write the simplest `malloc` that works: it asks the operating system for memory on every call.

### What an allocator does

A program can get memory from the operating system, but only in whole **pages** of 4 KiB, and every request is a **system call**, which takes hundreds of nanoseconds. Programs want blocks of 24 or 100 bytes, millions of times per second. The allocator sits in between. It gets large pieces of memory from the system, and hands out small ones.

It's an ordinary library. The kernel doesn't know about `malloc`: it only sees the pages.

### mmap

`mmap` asks for new pages:

```c
void *p = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
```

- `NULL` lets the kernel choose the address.
- `PROT_READ | PROT_WRITE` allows reading and writing, but not running code.
- `MAP_ANONYMOUS` means that the memory doesn't come from a file. It starts out as zeros.
- The kernel rounds `size` up to whole pages.
- On failure it returns `MAP_FAILED`, which isn't `NULL`.

### The rules for malloc

- `malloc(size)` returns the address of a block of at least `size` bytes, which no other block in use overlaps.
- The address must be a multiple of **16**. Some instructions require this for 16-byte values.
- If there isn't enough memory, it returns `NULL` and sets `errno` to `ENOMEM`.

### How your library gets used

Your code is compiled to a shared library, `liballocator.so`. `your_program.sh` runs a command with this library in the environment variable `LD_PRELOAD`:

```bash
$ ./your_program.sh ls
```

The dynamic linker loads libraries from `LD_PRELOAD` before all others. When `ls` calls `malloc`, the first library that has a function with this name wins: yours.

Most programs also need `calloc` and `realloc`, which you don't have yet. Your library and the C library would then manage the same blocks, and programs would crash. Until you've written the complete family, the tester uses a program of its own that only calls the functions you've implemented.

### Tests

The tester runs its program with your library:

```bash
$ ./your_program.sh driver fresh_blocks
```

It will allocate 400 blocks of 1 byte to 1 MB, and check that:

- every address is a multiple of 16,
- no blocks overlap, and they keep what is written to them,
- `malloc(1152921504606846976)` returns `NULL` and sets `errno` to `ENOMEM`.

### Notes

- To pass this stage, uncomment the code in the starter repository.
- Don't use {{#language_is_c}}`printf`{{/language_is_c}}{{#language_is_rust}}`println!` or `format!`{{/language_is_rust}} for debugging: it may allocate memory, which calls your `malloc`, which prints, and so on until the stack is full. The starter code has {{#language_is_c}}`debug_log`{{/language_is_c}}{{#language_is_rust}}`debug_log!`{{/language_is_rust}}, which doesn't allocate.
{{#language_is_rust}}
- The same goes for `Vec`, `Box` and `String` inside your allocator. You'll work with raw pointers and `unsafe` code instead. That's normal for an allocator: it creates the memory that the safe parts of Rust rely on.
{{/language_is_rust}}
