In this extension, you'll write code for graphics processors. GPUs are the reason that large language models exist: a single one can do trillions of multiplications per second.

### What's different about a GPU

A processor (CPU) has a few cores that are good at everything. A GPU has thousands of simple ones that all do the same thing, each with different data. So you don't write a loop. You write what happens to **one** element, and start a **thread** for every one of them.

**CUDA** is NVIDIA's version of C++ for this. You don't need an NVIDIA GPU here. If you don't have one, `gpu/build.sh` compiles the same code for your CPU. That's slower than a GPU, but it follows the same rules, and tells you about mistakes that would be hard to find on a real one.

{{#lang_is_python}}
### Just enough C++

Here's what looks different from Python:

```cpp
float add_up(const float *x, int n) {
    float sum = 0;
    for (int i = 0; i < n; i++) {
        sum += x[i];
    }
    return sum;
}
```

- Every variable has a type, and so does the result of a function. `void` means that there is none.
- The `for` loop starts with `i = 0`, runs as long as `i < n`, and adds 1 to `i` after each round. Statements end with a semicolon.
- `float *x` is a **pointer**: the place in memory where a list of floats starts. `x[i]` is number `i` of the list. `const` means that the function only reads it.
- A pointer doesn't know how long the list is, so the length is passed separately. C++ doesn't check whether you go past the end.
- There are no matrices, only lists. A matrix is stored row by row, as in the model file.
- `&d` is the place where the variable `d` itself is stored. A function that gets it can change `d`.
- `n * sizeof(float)` is the size of `n` floats in bytes.
- `condition ? a : b` is Python's `a if condition else b`.

{{/lang_is_python}}
### A kernel

A function that runs on the GPU is called a **kernel**. This one adds two lists of numbers:

```cpp
__global__ void add_kernel(const float *a, const float *b, float *sum, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) sum[i] = a[i] + b[i];
}
```

- `__global__` marks a function that runs on the GPU and is started by the CPU.
- All threads run the same code. The first line finds out which thread this is.

Threads come in groups, called **blocks**. `threadIdx.x` is the number of the thread within its block, `blockIdx.x` is the number of the block, and `blockDim.x` is the number of threads in each block. With blocks of 256 threads, thread 3 of block 2 is responsible for element 2 * 256 + 3 = 515.

A kernel is started with a special syntax, with the number of blocks and the number of threads per block:

```cpp
add_kernel<<<4, 256>>>(a, b, sum, 1000);
```

Only whole blocks can be started. This makes 1024 threads for 1000 elements, and that's why the kernel needs `if (i < n)`.

### Two memories

A GPU has its own memory, and a kernel can only use that. The CPU, in turn, can't read the GPU's memory. So the data has to be copied there and back:

```cpp
float *d;                                                            // will point to GPU memory
check(cudaMalloc(&d, n * sizeof(float)));                            // reserve it
check(cudaMemcpy(d, x, n * sizeof(float), cudaMemcpyHostToDevice));  // copy to the GPU
...                                                                  // start a kernel
check(cudaMemcpy(x, d, n * sizeof(float), cudaMemcpyDeviceToHost));  // copy back
cudaFree(d);
```

"Host" is the CPU, and "device" the GPU. Both kinds of pointers have the same type, so the compiler won't notice if you mix them up. Starting a kernel doesn't wait for it to finish, but copying back does.

### Tests

Add a kernel to `gpu/kernels.cu` that multiplies every number in a list by a factor, and this function to start it:

```cpp
extern "C" void scale(float *x, int n, float factor)
```

`x` is a normal array in CPU memory. Your function copies it to the GPU, starts the kernel, and copies the result back to `x`. `extern "C"` makes the function visible to other programming languages.

The tester builds your file with `gpu/build.sh` and calls the function directly, with lists of 1 to 5000 numbers. {{language_name}} isn't involved until the end of this extension.

### Notes

- To round the number of blocks up, use `(n + 255) / 256`. In C++, `/` between whole numbers rounds down.
- `check` is already in the file. It stops with a message when a CUDA function fails.
- On macOS, you need Apple's command line tools: `xcode-select --install`.
- `gpu/build.sh /tmp/kernels.so` builds the library, so you can look at compiler errors without running the tests.
