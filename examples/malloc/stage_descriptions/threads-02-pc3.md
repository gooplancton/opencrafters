In this stage, you'll handle blocks that are allocated in one thread and freed in another.

### The problem

Many programs are built like a pipeline: one thread reads messages, and passes them on to another one, which processes and frees them.

```
producer:  malloc → fill → send ──→ receive → use → free   :consumer
```

With a simple thread cache, the freed blocks go to the cache of the consumer. But the consumer never calls `malloc`, so it doesn't need them. The producer's cache is always empty, and it needs new memory all the time. Only a thousand messages exist at once, but memory use grows without end.

### Solutions

**With a thread cache:** limit how many blocks it can hold. When it's full, give half of them back to the shared slabs. The other threads get them with their next refill. Move many blocks at a time, so that you need the lock only rarely.

**With slabs that belong to threads:** `free` looks up the owner of the slab.

- If it's the current thread, `free` is as fast as before.
- If it's another one, this is a **remote free**. The current thread must not touch the data that the owner uses without a lock. Put the block in a separate place in the slab instead, such as a second bitmap or list, that is protected by a lock or changed with atomic instructions. The owner collects those blocks when it runs out of free ones.

The owner has to find the slabs with remote frees without searching all of them. The thread that frees the first block in a slab can add the slab to a list of the owner.

### Tests

One thread will allocate 1,500,000 messages of 64 to 512 bytes, and another one will check and free them. At most about 1,200 messages exist at a time. Memory use may grow by at most **24 MiB**.

### Notes

- With remote frees, `free` reads the owner of a slab while other threads may change it. Use {{#language_is_c}}`__atomic_load_n(&slab->owner, __ATOMIC_RELAXED)`{{/language_is_c}}{{#language_is_rust}}an `AtomicPtr` with `Ordering::Relaxed`{{/language_is_rust}}. On x86-64 and arm64, this is an ordinary load, not one of the slow atomic instructions.
- That check is safe without a lock. The answer "I'm the owner" can't become wrong in the meantime, because only the owner itself can give up a slab. If the answer is "someone else", take the lock, and look again.
