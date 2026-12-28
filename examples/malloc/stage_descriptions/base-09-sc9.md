In this stage, you'll make `malloc` find a free block without looking through all of them.

### The problem

Your free list has blocks of all sizes. If there are 20,000 small free blocks in it and the program asks for 2,000 bytes, `malloc` may look at each one, and find out 20,000 times that it's too small. Each step reads a different part of memory, which is often not in the cache.

### One list per size class

Keep many free lists, each for a range of sizes, a **size class**. `malloc` starts at the right one. The ranges should get wider as the sizes grow, so that you don't need too many. Four per power of two is common:

```
32–39   40–47   48–55   56–63   64–79   80–95   96–111   112–127   128–159 ...
```

You can compute the class without a loop. The position of the highest bit gives the power of two, and the two bits after it give the position within it. {{#language_is_c}}`63 - __builtin_clzll(size)` finds the highest bit.{{/language_is_c}}{{#language_is_rust}}`size.ilog2()` finds the highest bit.{{/language_is_rust}} It's a single machine instruction.

### Which list to look at

- The blocks in the class of the requested size can be a little too small. Look at a few of them, or skip this class.
- **Every** block in a higher class is large enough, so take the first one.

To skip empty lists quickly, keep a 64-bit number with one bit for each list that isn't empty. Then the first list at or after a certain class is again one instruction: {{#language_is_c}}`__builtin_ctzll`{{/language_is_c}}{{#language_is_rust}}`trailing_zeros`{{/language_is_rust}} counts the zeros below the lowest set bit.

### Tests

The tester will leave about 20,000 small free blocks between blocks that are in use, and 50 free blocks of 2,000 bytes. Then it will count the machine instructions of 50 calls to `malloc(2000)`. The limit is **1,000 instructions** per call, on average.

### Notes

- The tester runs your code one instruction at a time (with `ptrace`, like a debugger) to count them. The result doesn't depend on how fast your machine is.
- When you split or merge a block, it can end up in a different class. Always take it out of its list **before** you change its size.
