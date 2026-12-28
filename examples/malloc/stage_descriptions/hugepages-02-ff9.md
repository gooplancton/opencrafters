In this stage, you'll choose slabs and regions so that memory stays compact.

### The problem

A server handles a peak, and then most of its memory is freed. But the blocks that stay are everywhere. If a single block of 64 bytes is still in use, its slab can't be used for other sizes. If a single slab is in use, its region of 2 MiB can't be given back. The program needs 4 MiB, but it's spread over 25 huge pages, and the TLB and the cache have to cover all of them.

You can't move blocks: the program has their addresses. All you can choose is where **new** blocks go.

### Fill the fullest first

Programs replace their blocks over time. Old ones are freed, and new ones are allocated. When you need a slab with a free slot, there are usually many to choose from:

- If you choose an almost empty one, it gets new blocks, and stays in use.
- If you choose the **fullest** one, the almost empty slabs get no new blocks. Their last blocks are freed sooner or later, and then the whole slab is free.

The memory compacts itself. The same idea works one level higher: when you need a new slab, take it from the region that has the *fewest* free pages. Then nearly empty regions get a chance to become empty. Google's TCMalloc works like this. When it started to fill huge pages in this order, several of Google's largest services needed less CPU time, mostly because of fewer TLB misses.

### Finding the fullest

You don't need the exact order. Group the slabs of a size class by how full they are, for example in eighths, with a list for each group. Move a slab to another list only when it crosses a border. To keep `free` fast, store the number of used slots at which this happens in the slab. Then `free` needs a single comparison, which can also cover the case that the slab becomes empty.

For the regions, one list for each number of free pages is enough.

### Tests

1. The tester will allocate 400,000 blocks of 64 bytes and free about 85% of them, more in some places than in others. Then it will replace random blocks 1,000,000 times. In the end, the blocks may use at most **twice** as many 4 KiB pages as the minimum.
2. It will allocate 800,000 blocks of 64 bytes and free about 93% of them. Then it will replace random blocks 2,000,000 times, and the size of new blocks will change from 80 to 96, 112 and 128 bytes. In the end, the 7 MiB may be spread over at most **11 huge pages**.

### Notes

- Another policy that works well is to choose the slab or region with the lowest address. It fills memory from the bottom, and the top empties.
- An empty slab should go back to its region, so that other sizes can use it. But don't give back the slab that `malloc` is currently using. A program that allocates and frees a single block would make you create and destroy a slab every time.
