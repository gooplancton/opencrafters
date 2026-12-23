In this stage, you'll write the kernel that language models spend most of their time in.

### Matrix multiplication

Multiplying an `n` by `m` matrix `a` with an `m` by `p` matrix `b` gives an `n` by `p` matrix `c`:

```
c[i, j] = a[i, 0] * b[0, j]  +  a[i, 1] * b[1, j]  +  ...  +  a[i, m-1] * b[m-1, j]
```

Row `i` of `a` meets column `j` of `b`. The numbers of `c` don't depend on each other, so they can all be computed at the same time. That's exactly what a GPU is made for: one thread for each number of `c`.

### Two dimensions

For a matrix, it's convenient if the threads are arranged in two dimensions as well. `dim3` describes a grid, first the width, then the height:

```cpp
dim3 blocks((width + 15) / 16, (height + 15) / 16);
my_kernel<<<blocks, dim3(16, 16)>>>(...);
```

Each block now has 16 by 16 threads. In the kernel, `threadIdx`, `blockIdx` and `blockDim` have an `x` and a `y`:

```cpp
int column = blockIdx.x * blockDim.x + threadIdx.x;
int row    = blockIdx.y * blockDim.y + threadIdx.y;
```

### Tests

Add this function and its kernel to `gpu/kernels.cu`:

```cpp
extern "C" void matmul(const float *a, const float *b, float *c, int n, int m, int p)
```

All matrices are stored row by row. `a` and `b` are the input, and `c` is where the result goes. The tester calls it with matrices of different shapes, including some with a single row or column.

### Notes

- Memory from `cudaMalloc` isn't filled with zeros. It contains whatever was there before. The tests fill it with an invalid number (NaN), so you'll notice if you add something to it.
- Add up the sum in a normal variable, and write to `c` once at the end. Every thread has its own copy of the variables in a kernel, and those are much faster than GPU memory.
- The rows and columns of `c` are `n` and `p`. Which of them is `x`?
