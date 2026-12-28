In this stage, you'll recycle the memory of threads that have ended.

### The problem

Some programs start a new thread for every task. Each one gets its own free blocks or slabs. When it ends, nobody can reach them anymore. With 64 KiB per thread, 10,000 short tasks cost more than 600 MiB.

### Running code when a thread ends

The pthread library can call a function when a thread ends:

```c
pthread_key_t key;
pthread_key_create(&key, thread_exit);  // once, when your library is loaded
pthread_setspecific(key, my_cache);     // in each thread, when it creates its cache
```

`thread_exit` gets the value that the thread stored, if it isn't `NULL`.

### What to do with the memory

- **Thread caches:** give all blocks back to the shared slabs, and recycle the cache itself.
- **Slabs that belong to threads:** empty slabs can go back to their region. The others have blocks that are still in use: the program can pass them to other threads, and they stay valid after their thread is gone. These slabs become **abandoned**, they have no owner. When a thread needs a slab, it adopts an abandoned one before it gets a new one.

Don't forget blocks in abandoned slabs that are freed later. There's no owner who would collect them, so the thread that frees such a block has to do the rest itself, with the lock held.

### Tests

The tester will start 2,000 threads, one after the other. Each one uses 100 blocks of up to 1,500 bytes at a time, and leaves one block behind, which the main thread frees later. All blocks must keep their contents, and memory use may grow by at most **16 MiB**.

### Notes

- Other destructors can run after yours, and call `malloc` or `free`. Your code must still work then: set the thread-local variable to `NULL`, and create a new cache if it's needed. If you call `pthread_setspecific` again, the library also calls your function again.
- `pthread_setspecific` can call `calloc` itself. Set your thread-local variable **before** you call it.
- A slab can become abandoned while another thread is freeing a block in it. Check the owner again after you've taken the lock.
