In this last stage, you'll use an arena again for the next request.

### Warm memory

A server that creates and destroys an arena for each request gets memory that was last used by someone else, a while ago. It's probably not in the cache.

```c
void arena_reset(struct arena *arena);
```

`arena_reset` makes the arena empty, but keeps its memory. The next request starts at the same address as the one before, where every line is still in the **L1 cache**. No allocator that has to work for all programs can guarantee this.

### How much to keep

If a request needed several chunks, the next one probably needs as much. Keep the *largest* chunk, and free the others. After a few requests, a single chunk is enough, and your arena doesn't need the allocator anymore.

But once a day, there's a request that needs 64 MiB. If you keep all of that, the server never gets the memory back, and each of its threads can have such an arena. So set a limit, for example 1 MiB, and always free chunks that are larger.

### Tests

The tester will use one arena for many requests, with `arena_reset` after each one:

- For 1,000 requests with 80 blocks (about 14 KiB), at most 2% of the accesses may miss the simulated L1 cache.
- For 200 requests with 1,000 blocks (about 180 KiB), your library may make at most 10 system calls, after a warm-up.
- After a request of 64 MiB and a small one, memory use may be at most 8 MiB higher than before.

### Notes

- The tester's requests fit in the cache. If you start with a different chunk for every request, or use the kept chunk only after a new one, the misses add up quickly.

Congratulations! You started with one `mmap` for each block, and ended with an allocator that knows about cache lines, sets, the TLB, huge pages and threads. If you'd like to continue, run your favorite program with it, measure where the time goes, and find out what it needs next.
