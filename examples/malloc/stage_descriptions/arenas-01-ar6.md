In this stage, you'll add a second interface to your allocator, for blocks that are freed at the same time.

### Lifetimes

`malloc` knows nothing about a block except its size. So it groups blocks by size, which is a good guess. But the program often knows more. A web server allocates hundreds of blocks while it handles a request: strings, headers, a tree with parsed JSON. They're used together, and when the response is sent, all of them are garbage.

An **arena** (also called region or pool) uses this. All blocks of a request come from the same arena, and there's no `free` for a single block. The program destroys the whole arena at once:

```c
struct arena *arena_create(void);
void *arena_malloc(struct arena *arena, size_t size);
void arena_destroy(struct arena *arena);
```

### Why it's faster

- **Allocation** is a bump allocator again: round up, compare, add. There are no size classes, no bitmap and no lookup.
- **Freeing** takes the same time for ten blocks and for ten thousand.
- **Locality**: the blocks of a request are next to each other, whatever their sizes. In your slabs, blocks of 20 different sizes are in 20 different places, mixed with those of all other requests.

This doesn't mean that slabs were a mistake. They're the better choice when blocks of the same size are used together, and freed at different times. The best place for a block depends on what the program does with it.

### Implementation

An arena gets its memory in chunks, from your own allocator. If a chunk is full, take another one, and keep them in a linked list, so that `arena_destroy` finds them all. Start with a small chunk, for example 16 KiB, and double the size each time. Then small arenas don't waste much, and large ones need only a few chunks.

### Tests

The tester will check that:

- blocks from `arena_malloc` are aligned to 16 bytes and don't overlap,
- when 64 requests with 80 blocks of 16 to 700 bytes each run at the same time, reading all blocks of one request (about 14 KiB) takes at most **8 TLB misses** on average,
- after 50,000 arenas were created and destroyed, some with a block of 1 MiB, memory use is at most 16 MiB higher,
- `arena_destroy` takes at most **20,000 instructions** for an arena with 50,000 blocks.

### Notes

- Arenas aren't safe to use from several threads at once, and that's fine: a request usually belongs to one thread. Different arenas can be used at the same time.
- A block can be larger than your next chunk.
- Your library must export the new functions, like `malloc`.{{#language_is_c}} Without `EXPORT`, they're hidden, because `compile.sh` uses `-fvisibility=hidden`.{{/language_is_c}}{{#language_is_rust}} They need `#[no_mangle]` and `pub extern "C"`.{{/language_is_rust}}
