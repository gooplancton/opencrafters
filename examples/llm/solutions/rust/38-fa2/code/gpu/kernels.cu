#include <cuda_runtime.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

#define BLOCK 256
#define TILE 16

static void check(cudaError_t error) {
    if (error != cudaSuccess) {
        fprintf(stderr, "CUDA error: %s\n", cudaGetErrorString(error));
        exit(1);
    }
}

__global__ void scale_kernel(float *x, int n, float factor) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) x[i] *= factor;
}

extern "C" void scale(float *x, int n, float factor) {
    float *d;
    check(cudaMalloc(&d, n * sizeof(float)));
    check(cudaMemcpy(d, x, n * sizeof(float), cudaMemcpyHostToDevice));
    scale_kernel<<<(n + BLOCK - 1) / BLOCK, BLOCK>>>(d, n, factor);
    check(cudaMemcpy(x, d, n * sizeof(float), cudaMemcpyDeviceToHost));
    cudaFree(d);
}

// c[i, j] = sum over k of a[i, k] * b[k, j], with one thread for every number of c.
__global__ void matmul_kernel(const float *a, const float *b, float *c, int n, int m, int p) {
    int i = blockIdx.y * blockDim.y + threadIdx.y, j = blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= n || j >= p) return;
    float sum = 0;
    for (int k = 0; k < m; k++) sum += a[i * m + k] * b[k * p + j];
    c[i * p + j] = sum;
}

extern "C" void matmul(const float *a, const float *b, float *c, int n, int m, int p) {
    float *da, *db, *dc;
    check(cudaMalloc(&da, n * m * sizeof(float)));
    check(cudaMalloc(&db, m * p * sizeof(float)));
    check(cudaMalloc(&dc, n * p * sizeof(float)));
    check(cudaMemcpy(da, a, n * m * sizeof(float), cudaMemcpyHostToDevice));
    check(cudaMemcpy(db, b, m * p * sizeof(float), cudaMemcpyHostToDevice));
    dim3 grid((p + TILE - 1) / TILE, (n + TILE - 1) / TILE);
    matmul_kernel<<<grid, dim3(TILE, TILE)>>>(da, db, dc, n, m, p);
    check(cudaMemcpy(c, dc, n * p * sizeof(float), cudaMemcpyDeviceToHost));
    cudaFree(da);
    cudaFree(db);
    cudaFree(dc);
}

// c[i, j] = sum over k of a[i, k] * b[k, j], one tile of k at a time.
__global__ void matmul_tiled_kernel(const float *a, const float *b, float *c, int n, int m, int p) {
    __shared__ float ta[TILE][TILE], tb[TILE][TILE];
    int y = threadIdx.y, x = threadIdx.x;
    int i = blockIdx.y * TILE + y, j = blockIdx.x * TILE + x;
    float sum = 0;
    for (int start = 0; start < m; start += TILE) {
        ta[y][x] = i < n && start + x < m ? a[i * m + start + x] : 0;
        tb[y][x] = j < p && start + y < m ? b[(start + y) * p + j] : 0;
        __syncthreads();
        for (int k = 0; k < TILE; k++) sum += ta[y][k] * tb[k][x];
        __syncthreads();
    }
    if (i < n && j < p) c[i * p + j] = sum;
}

extern "C" void matmul_tiled(const float *a, const float *b, float *c, int n, int m, int p) {
    float *da, *db, *dc;
    check(cudaMalloc(&da, n * m * sizeof(float)));
    check(cudaMalloc(&db, m * p * sizeof(float)));
    check(cudaMalloc(&dc, n * p * sizeof(float)));
    check(cudaMemcpy(da, a, n * m * sizeof(float), cudaMemcpyHostToDevice));
    check(cudaMemcpy(db, b, m * p * sizeof(float), cudaMemcpyHostToDevice));
    dim3 grid((p + TILE - 1) / TILE, (n + TILE - 1) / TILE);
    matmul_tiled_kernel<<<grid, dim3(TILE, TILE)>>>(da, db, dc, n, m, p);
    check(cudaMemcpy(c, dc, n * p * sizeof(float), cudaMemcpyDeviceToHost));
    cudaFree(da);
    cudaFree(db);
    cudaFree(dc);
}

// One block per row. The threads share the row and combine their results.
__global__ void softmax_kernel(float *x, int cols) {
    __shared__ float part[BLOCK];
    float *row = x + (size_t)blockIdx.x * cols;
    int t = threadIdx.x;
    float best = -INFINITY;
    for (int i = t; i < cols; i += BLOCK) best = fmaxf(best, row[i]);
    part[t] = best;
    __syncthreads();
    for (int step = BLOCK / 2; step > 0; step /= 2) {
        if (t < step) part[t] = fmaxf(part[t], part[t + step]);
        __syncthreads();
    }
    best = part[0];
    __syncthreads();
    float sum = 0;
    for (int i = t; i < cols; i += BLOCK) sum += row[i] = expf(row[i] - best);
    part[t] = sum;
    __syncthreads();
    for (int step = BLOCK / 2; step > 0; step /= 2) {
        if (t < step) part[t] += part[t + step];
        __syncthreads();
    }
    for (int i = t; i < cols; i += BLOCK) row[i] /= part[0];
}

extern "C" void softmax(float *x, int rows, int cols) {
    float *d;
    size_t bytes = (size_t)rows * cols * sizeof(float);
    check(cudaMalloc(&d, bytes));
    check(cudaMemcpy(d, x, bytes, cudaMemcpyHostToDevice));
    softmax_kernel<<<rows, BLOCK>>>(d, cols);
    check(cudaMemcpy(x, d, bytes, cudaMemcpyDeviceToHost));
    cudaFree(d);
}

// ------------------------------------------------- the model on the GPU

extern "C" float *upload(const float *x, size_t count) {
    float *d;
    check(cudaMalloc(&d, count * sizeof(float)));
    check(cudaMemcpy(d, x, count * sizeof(float), cudaMemcpyHostToDevice));
    return d;
}

// out[i, j] = sum over k of x[i, k] * w[j, k]: like matmul, but with w transposed.
__global__ void linear_kernel(const float *w, const float *x, float *out, int n, int inputs, int outputs) {
    __shared__ float tx[TILE][TILE], tw[TILE][TILE];
    int row = threadIdx.y, col = threadIdx.x;
    int i = blockIdx.y * TILE + row, j = blockIdx.x * TILE + row;
    float sum = 0;
    for (int start = 0; start < inputs; start += TILE) {
        int k = start + col;
        tx[row][col] = i < n && k < inputs ? x[(size_t)i * inputs + k] : 0;
        tw[row][col] = j < outputs && k < inputs ? w[(size_t)j * inputs + k] : 0;
        __syncthreads();
        for (int t = 0; t < TILE; t++) sum += tx[row][t] * tw[col][t];
        __syncthreads();
    }
    j = blockIdx.x * TILE + col;
    if (i < n && j < outputs) out[(size_t)i * outputs + j] = sum;
}

extern "C" void linear(const float *w, const float *x, float *out, int n, int inputs, int outputs) {
    // The buffers stay allocated, because this runs many times for every token.
    static float *dx, *dout;
    static size_t size_x, size_out;
    size_t need_x = (size_t)n * inputs, need_out = (size_t)n * outputs;
    if (need_x > size_x) {
        cudaFree(dx);
        check(cudaMalloc(&dx, (size_x = need_x) * sizeof(float)));
    }
    if (need_out > size_out) {
        cudaFree(dout);
        check(cudaMalloc(&dout, (size_out = need_out) * sizeof(float)));
    }
    check(cudaMemcpy(dx, x, need_x * sizeof(float), cudaMemcpyHostToDevice));
    dim3 grid((outputs + TILE - 1) / TILE, (n + TILE - 1) / TILE);
    linear_kernel<<<grid, dim3(TILE, TILE)>>>(w, dx, dout, n, inputs, outputs);
    check(cudaMemcpy(out, dout, need_out * sizeof(float), cudaMemcpyDeviceToHost));
}

// ------------------------------------------------------- fast attention

// One thread per query. It sees every score once, and keeps the largest score
// so far, the sum of the weights and the weighted sum of the values.
#define MAX_D 128

__global__ void weighted_sum_kernel(const float *scores, const float *values, float *out, int queries, int n, int d) {
    int q = blockIdx.x * blockDim.x + threadIdx.x;
    if (q >= queries) return;
    float best = -INFINITY, sum = 0, result[MAX_D];
    for (int j = 0; j < d; j++) result[j] = 0;
    for (int i = 0; i < n; i++) {
        float score = scores[(size_t)q * n + i];
        if (score > best) {
            float shrink = expf(best - score);
            best = score;
            sum *= shrink;
            for (int j = 0; j < d; j++) result[j] *= shrink;
        }
        float weight = expf(score - best);
        sum += weight;
        for (int j = 0; j < d; j++) result[j] += weight * values[(size_t)i * d + j];
    }
    for (int j = 0; j < d; j++) out[(size_t)q * d + j] = result[j] / sum;
}

extern "C" void weighted_sum(const float *scores, const float *values, float *out, int queries, int n, int d) {
    float *ds = upload(scores, (size_t)queries * n), *dv = upload(values, (size_t)n * d), *dout;
    check(cudaMalloc(&dout, (size_t)queries * d * sizeof(float)));
    weighted_sum_kernel<<<(queries + 63) / 64, 64>>>(ds, dv, dout, queries, n, d);
    check(cudaMemcpy(out, dout, (size_t)queries * d * sizeof(float), cudaMemcpyDeviceToHost));
    cudaFree(ds);
    cudaFree(dv);
    cudaFree(dout);
}

// One block for every TILE queries, one thread per query. The block goes
// through the keys and values one tile at a time.
__global__ void flash_kernel(const float *q, const float *k, const float *v, float *out, int n, int d) {
    __shared__ float tk[TILE][MAX_D], tv[TILE][MAX_D];
    int row = blockIdx.x * TILE + threadIdx.x;
    float best = -INFINITY, sum = 0, query[MAX_D], result[MAX_D];
    for (int j = 0; j < d; j++) {
        query[j] = row < n ? q[(size_t)row * d + j] : 0;
        result[j] = 0;
    }
    int last = min((int)(blockIdx.x + 1) * TILE, n);  // no query of this block looks further
    for (int start = 0; start < last; start += TILE) {
        int mine = start + threadIdx.x;
        for (int j = 0; j < d && mine < n; j++) {
            tk[threadIdx.x][j] = k[(size_t)mine * d + j];
            tv[threadIdx.x][j] = v[(size_t)mine * d + j];
        }
        __syncthreads();
        for (int t = 0; t < TILE && start + t <= row && row < n; t++) {
            float score = 0;
            for (int j = 0; j < d; j++) score += query[j] * tk[t][j];
            score /= sqrtf(d);
            if (score > best) {
                float shrink = expf(best - score);
                best = score;
                sum *= shrink;
                for (int j = 0; j < d; j++) result[j] *= shrink;
            }
            float weight = expf(score - best);
            sum += weight;
            for (int j = 0; j < d; j++) result[j] += weight * tv[t][j];
        }
        __syncthreads();
    }
    if (row < n)
        for (int j = 0; j < d; j++) out[(size_t)row * d + j] = result[j] / sum;
}

extern "C" void flash_attention(const float *q, const float *k, const float *v, float *out, int n, int d) {
    size_t count = (size_t)n * d;
    float *dq = upload(q, count), *dk = upload(k, count), *dv = upload(v, count), *dout;
    check(cudaMalloc(&dout, count * sizeof(float)));
    flash_kernel<<<(n + TILE - 1) / TILE, TILE>>>(dq, dk, dv, dout, n, d);
    check(cudaMemcpy(out, dout, count * sizeof(float), cudaMemcpyDeviceToHost));
    cudaFree(dq);
    cudaFree(dk);
    cudaFree(dv);
    cudaFree(dout);
}
