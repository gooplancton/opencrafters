In this stage, you'll make sure that threads don't slow each other down without knowing it.

### False sharing

CPU cores keep their caches consistent. When a core writes to a cache line, all other cores have to throw away their copy, and get the line again when they need it. That takes 50 to 100 nanoseconds.

This is necessary if threads really share data. But the CPU only knows lines, not blocks. If two threads have two different small blocks in the same line, each write of one thread slows down the other:

```
one cache line:  [ counter of thread A | counter of thread B | ... ]
```

This is called **false sharing**. It's hard to find, because the program looks correct: every thread uses only its own data. It's the allocator that put them together.

### Two ways to cause it

**Actively:** two threads call `malloc` at the same time, and get neighboring blocks from the same slab. If a refill always takes a group of slots that starts and ends at the border of a cache line, new blocks don't have this problem. 32 slots are always whole lines, if sizes are multiples of 16 and the first slot starts on a line.

**Passively:** one thread allocates several small blocks that share a line, and gives them to different threads. Until here, it's the program's fault. But then each thread frees its block, and calls `malloc` again. With a thread cache, it gets back **the same block**, which still shares a line with those of the other threads. The program got rid of its mistake, but the allocator makes it permanent.

Passive false sharing can only be avoided if a freed block goes back to where it came from, not to the thread that freed it. Slabs that belong to threads solve both problems:

- A thread gets blocks only from its own slabs, so blocks from different threads are never on the same line.
- A remote free returns the block to the owner of the slab. The other thread can't get it.

### Tests

Four threads will call `malloc` at the same time, again and again, for blocks of 8, 24 and 40 bytes:

1. with no blocks allocated before,
2. after the main thread allocated blocks and dealt them out in turn, and each thread frees one of them before each `malloc`.

In both cases, **no cache line** may have blocks of two different threads in the end.

### Notes

- If you have a thread cache, you don't have to throw everything away. Keep it, but let `free` use it only for blocks from slabs of the current thread.
- An abandoned slab with blocks in use can be adopted by another thread. Then a line can have blocks of two threads, one of which is gone. This is accepted in practice.
- This is the design of mimalloc and of the Hoard allocator, which was the first one to solve this problem, in 2000.

Congratulations! Your allocator now has the most important ideas of the allocators that large servers use today.
