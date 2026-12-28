In this stage, you'll keep your allocator from scrambling memory.

### The problem

In a new slab, consecutive calls to `malloc` return consecutive addresses. A program that builds a list and walks through it reads memory from front to back. That's ideal: several nodes share a cache line, and the CPU notices the pattern and loads the next lines in advance (**prefetching**).

After the program has run for a while, this is lost. A free list returns blocks in the reverse order of the calls to `free`, and programs free blocks in all kinds of orders. The next list the program builds jumps back and forth through memory:

```
new slab:          node 1 → 2 → 3 → 4 → 5 → 6
after many frees:  node 4 → 1 → 6 → 3 → 2 → 5
```

Nothing is wrong with the program, and it got slower only because of what happened before.

### Bitmaps

Instead of a list, keep a **bitmap** for each slab, with one bit per slot: 1 means free. `malloc` takes the lowest bit that is set, and `free` sets a bit. It doesn't matter in which order the blocks were freed, because the bitmap has no memory of it. New blocks always come in the order of their addresses.

- {{#language_is_c}}`__builtin_ctzll(bits)`{{/language_is_c}}{{#language_is_rust}}`bits.trailing_zeros()`{{/language_is_rust}} finds the lowest set bit, and `bits & (bits - 1)` clears it.
- A slab of 64 KiB has up to 4,096 slots, which is 64 words. Remember the first word that can have free slots, so you don't start at 0 every time.
- To find the bit for an address, `free` has to divide by the slot size. A division takes much longer than a multiplication, so many allocators store `2^40 / size + 1` in the slab, multiply by it, and shift the result to the right by 40 bits.

Bitmaps have another advantage. A free list writes into every free block, so `malloc` and `free` load its line into the cache. With a bitmap, the allocator never touches the blocks.

### Tests

The tester will allocate 200,000 blocks of 32 bytes, and free them in random order. Then it will build a list of 40,000 nodes of 32 bytes, and walk through it on the simulated CPU:

|                                     | Cache misses  | TLB misses   |
|-------------------------------------|---------------|--------------|
| All 200,000 blocks were freed       | at most 24,000 | at most 2,000 |
| Only half of them were freed        | at most 36,000 | at most 2,000 |

### Notes

- Stay in one slab as long as it has free slots, before you take another one.
- You can also keep your lists and sort them from time to time. mimalloc has many short lists, one for each slab, for a similar reason.
