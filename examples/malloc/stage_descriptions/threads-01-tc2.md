In this stage, you'll let threads allocate without a lock.

### What a lock costs

Even if no other thread is waiting, locking and unlocking a mutex takes two **atomic instructions**, with about 20 cycles each. That can be as much as the rest of a fast `malloc`. If several threads need the lock, it gets much worse. The cache line with the lock moves from core to core, and threads wait for each other. A program with 16 threads can then be slower than with one.

### Give each thread its own blocks

If only one thread can reach some data, it needs no lock. A **thread-local variable** has a separate value in each thread:

{{#language_is_c}}
```c
static __thread struct cache *my_cache;
```
{{/language_is_c}}
{{#language_is_rust}}
```rust
thread_local! {
    static MY_CACHE: Cell<*mut Cache> = const { Cell::new(ptr::null_mut()) };
}
```

`const { ... }` and a type without a destructor are important here. Otherwise, Rust has to initialize the variable or register the destructor at the first access, which may allocate memory.
{{/language_is_rust}}

The simple design is a **thread cache**: some free blocks of each size class for every thread. `free` puts blocks into the cache of its thread, and `malloc` takes them from there. Only when the cache is empty, `malloc` takes the lock and gets a new supply, many blocks at once.

The other design is that each thread owns whole **slabs**. It takes the lock only when it needs a new slab.

Both pass this stage. The other stages in this extension show the problems of the first design one by one, and the last one is about blocks of different threads in the same slab. If you'd like to build this only once, read all four stages first, and consider the second design.

### Tests

The tester will allocate and free 16 blocks of 16 to 736 bytes, 10 times, after a warm-up. During this:

- no atomic instruction may run (on x86-64: those with a `lock` prefix, and `xchg` with memory),
- a `malloc` and a `free` may take at most **200 instructions** together, on average.

It will also show how long 4 threads take for 1,000,000 calls each, compared with libc's allocator.

### Notes

- Refill the cache in the order of addresses, or you lose the locality from the earlier stages.
- Keep the path that runs most often short, and move everything else to separate functions that aren't inlined{{#language_is_c}} (`__attribute__((noinline))`){{/language_is_c}}{{#language_is_rust}} (`#[inline(never)]`){{/language_is_rust}}.
{{#language_is_c}}
- By default, a thread-local variable in a shared library is reached through a function call. The flag `-ftls-model=initial-exec` in `compile.sh` replaces it with one memory access. This works because `LD_PRELOAD` loads your library when the program starts.
{{/language_is_c}}
