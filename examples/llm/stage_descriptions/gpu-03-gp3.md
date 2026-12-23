In this stage, you'll make the multiplication faster, by letting threads work together.

### Memory is the problem

The first version works, but it's wasteful. All threads that compute row 5 of `c` read the same row 5 of `a`. In a block of 16 by 16 threads, every number is fetched from GPU memory 16 times, and fetching takes far longer than multiplying.

### Shared memory

Each block has a small amount of very fast memory that all of its threads can use. It's called **shared memory**. In a kernel, you declare it like this:

```cpp
__shared__ float tile[16][16];
```

This is one array for the whole block, not one per thread. It's only a few kilobytes, so a whole matrix won't fit, but a square piece of it, a **tile**, does.

The plan is to split the long sum over `k` into pieces of 16:

```
for each piece of 16 values of k:
    load a 16 x 16 tile of a, and a 16 x 16 tile of b, into shared memory
    each thread adds its 16 products, and reads the numbers from the tiles
```

Each of the 256 threads loads **one** number of each tile, and then uses 16 of each, which were mostly loaded by others.

### Waiting for each other

The threads of a block don't run at exactly the same speed. When a thread starts to multiply, others might still be loading. So there's a barrier:

```cpp
__syncthreads();
```

No thread of the block gets past this line until all of them have reached it. You need it wherever threads read something that other threads have written. And there's a second, less obvious place: before you **overwrite** something that others might still be reading.

Every thread of the block has to reach the barrier. If some of them have left the kernel with `return` before, the others wait forever on a GPU. (On the CPU, you get an error message.) So threads outside the matrix have to keep going, too.

### Tests

Add this function to `gpu/kernels.cu`. It does the same as `matmul`:

```cpp
extern "C" void matmul_tiled(const float *a, const float *b, float *c, int n, int m, int p)
```

The tester checks the result, for matrices whose size isn't a multiple of 16, too. When the kernels run on the CPU, it also checks that the threads waited for each other.

### Notes

- Where a tile goes over the edge of the matrix, fill it with zeros. Those products then don't change the sum.
- Draw the tiles on paper. The rows of `a`'s tile belong to the rows of the block, but which part of `b` does this block need?
- Without the barriers, the CPU version gives wrong results every time. On a GPU it can work a thousand times and then fail once, which is much worse.
