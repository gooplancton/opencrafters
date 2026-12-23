In this stage, you'll write a kernel in which the threads need one common result. Softmax is a good example. Your model will still compute its own softmax in {{language_name}}, but you'll find the same technique in many GPU programs.

### Reductions

Multiplying is easy to split, because every thread has its own result. Softmax is different: each number depends on the maximum and the sum of its whole row.

Turning many numbers into one, such as a sum or a maximum, is called a **reduction**. If all threads added their number to the same variable at the same time, they'd overwrite each other's results. Instead, they work like a tournament. With 8 threads:

```
thread     0    1    2    3    4    5    6    7

           3    1    4    1    5    9    2    6
round 1    8   10    6    7                        0 adds 4's number, 1 adds 5's ...
round 2   14   17                                  0 adds 2's number, 1 adds 3's
round 3   31                                       0 adds 1's number
```

In each round, half of the threads take over the number of a partner, and the others are done. After 3 rounds, thread 0 has the sum of all 8 numbers. For 256 threads, it takes 8 rounds.

The numbers have to be in shared memory, where the partner can read them. And all threads have to wait for each other after every round, even those that are already done.

### Softmax on a GPU

One block takes care of one row. A row can have more numbers than the block has threads, so each thread takes several: with 256 threads, thread 3 is responsible for the columns 3, 259, 515, and so on. Then:

1. Each thread finds the maximum of its own numbers. A reduction gives the maximum of the row.
2. Each thread replaces its numbers with `exp(number - maximum)`, and adds them up. A second reduction gives the sum of the row.
3. Each thread divides its numbers by the sum.

### Tests

Add this function to `gpu/kernels.cu`:

```cpp
extern "C" void softmax(float *x, int rows, int cols)
```

It replaces every row of `x` with its softmax. The tester uses rows with 8 to 1000 numbers, and some with values far below and above 0.

### Notes

- In a row with 8 numbers, most of the 256 threads have nothing to do, but they still take part in the reductions. What should they contribute to a maximum, and what to a sum?
- `expf` and `fmaxf` always compute with 32-bit floats. Most GPUs are much slower with 64 bits. C++ also has a constant for infinity: `INFINITY`.
- If you use the same shared array for both reductions, make sure that every thread has read the maximum before anyone overwrites it.
