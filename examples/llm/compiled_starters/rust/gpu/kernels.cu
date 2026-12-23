// Your GPU code, in CUDA C++. You need it from the "GPU kernels in CUDA"
// extension on. Until then, you can ignore this directory.
#include <cuda_runtime.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

// CUDA functions return an error code. Wrap the calls in check(...) so that a
// problem doesn't go unnoticed.
static void check(cudaError_t error) {
    if (error != cudaSuccess) {
        fprintf(stderr, "CUDA error: %s\n", cudaGetErrorString(error));
        exit(1);
    }
}
