In this stage, you'll make your allocator work in programs with several threads.

### The problem

Two threads call `malloc` at the same time. Both look at the first free block, both find it large enough, and both take it. Now two parts of the program write to the same memory.

### A lock

The simplest solution is one **mutex** around everything that touches shared data: the free lists, the headers of neighbors, and the chunks.

{{#language_is_c}}
```c
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
```

A mutex that is initialized like this doesn't need any setup, so it works even if `malloc` is called before your library's constructor runs.
{{/language_is_c}}
{{#language_is_rust}}
`std::sync::Mutex` works in an allocator on Linux: it doesn't allocate, and `Mutex::new` can initialize a `static`. You'll have to tell the compiler that your data can move between threads, because raw pointers aren't `Send`. You can also wrap a `libc::pthread_mutex_t`. This will help in the next stage, where you have to lock in one function and unlock in another.
{{/language_is_rust}}

Hold the lock only while you need it. System calls for mapped blocks, and `memset` or `memcpy` for `calloc` and `realloc`, can run without it.

With one lock, threads wait for each other. The threads extension solves this.

### Tests

The tester will start 6 threads that allocate, resize and free blocks of random sizes. They also swap blocks with each other, so a block is often freed by a different thread than the one that allocated it. All blocks must keep their contents, and memory use may grow by at most 48 MiB.

### Notes

- A normal mutex can't be locked twice by the same thread. If `realloc` holds the lock and calls your `malloc`, the program stops forever. It helps to have internal functions that expect the lock to be held already, and exported ones that take it.
- Don't forget to unlock when you return early, for example when there's no memory.
