// Runs CUDA kernels on the CPU, for machines without an NVIDIA GPU.
//
// gpu/build.sh uses this file in place of NVIDIA's <cuda_runtime.h>. It covers
// what this challenge needs, not all of CUDA. You don't need to read or change
// it, but it's a decent summary of how a GPU runs your code: a grid of
// blocks, and in every block a group of threads that take turns.
//
// Every thread of a block is a "fiber" with its own small stack. A fiber runs
// until it reaches __syncthreads(), then the next one continues. Blocks are
// spread over the CPU's cores.
//
// Set CUDA_CPU_CHECK=1 to find memory mistakes: host code that touches device
// memory and kernels that run past the end of an allocation then crash at the
// exact spot. It's slower, and the tester turns it on for you.
#pragma once

#include <sys/mman.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <condition_variable>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <map>
#include <mutex>
#include <thread>
#include <type_traits>
#include <vector>

// ------------------------------------------------------------- the language

#define __global__
#define __device__
#define __host__
#define __constant__ static
#define __forceinline__ inline
// Only one block at a time runs on a CPU thread, so its fibers share this.
#define __shared__ static thread_local

struct uint3 { unsigned x, y, z; };
struct int3 { int x, y, z; };
struct float2 { float x, y; };
struct float3 { float x, y, z; };
struct float4 { float x, y, z, w; };
struct dim3 {
    unsigned x, y, z;
    dim3(unsigned x = 1, unsigned y = 1, unsigned z = 1) : x(x), y(y), z(z) {}
};
inline float2 make_float2(float x, float y) { return {x, y}; }

using std::max;
using std::min;

namespace cuda_cpu {
inline thread_local uint3 thread_idx, block_idx;
inline thread_local dim3 block_dim, grid_dim;
void barrier();
}  // namespace cuda_cpu

#define threadIdx (cuda_cpu::thread_idx)
#define blockIdx (cuda_cpu::block_idx)
#define blockDim (cuda_cpu::block_dim)
#define gridDim (cuda_cpu::grid_dim)
#define __syncthreads() cuda_cpu::barrier()

inline float atomicAdd(float *address, float value) {
    static_assert(sizeof(std::atomic<float>) == sizeof(float), "");
    auto *a = reinterpret_cast<std::atomic<float> *>(address);
    float old = a->load();
    while (!a->compare_exchange_weak(old, old + value)) {}
    return old;
}
inline int atomicAdd(int *address, int value) { return __atomic_fetch_add(address, value, __ATOMIC_SEQ_CST); }

// ---------------------------------------------------------------- the fibers

extern "C" void cuda_cpu_switch(void **save_sp, void *load_sp);

#ifdef __APPLE__
#define CUDA_CPU_SYMBOL "_cuda_cpu_switch"
#define CUDA_CPU_WEAK ".globl " CUDA_CPU_SYMBOL "\n.weak_definition " CUDA_CPU_SYMBOL "\n"
#else
#define CUDA_CPU_SYMBOL "cuda_cpu_switch"
#define CUDA_CPU_WEAK ".weak " CUDA_CPU_SYMBOL "\n.type " CUDA_CPU_SYMBOL ", %function\n"
#endif

// Saves the registers a function must preserve, swaps stacks, restores them.
#if defined(__x86_64__)
__asm__(".text\n.p2align 4\n" CUDA_CPU_WEAK CUDA_CPU_SYMBOL ":\n"
        "pushq %rbp\npushq %rbx\npushq %r12\npushq %r13\npushq %r14\npushq %r15\n"
        "movq %rsp, (%rdi)\nmovq %rsi, %rsp\n"
        "popq %r15\npopq %r14\npopq %r13\npopq %r12\npopq %rbx\npopq %rbp\nretq\n");
#elif defined(__aarch64__)
__asm__(".text\n.p2align 4\n" CUDA_CPU_WEAK CUDA_CPU_SYMBOL ":\n"
        "sub sp, sp, #160\n"
        "stp x19, x20, [sp, #0]\nstp x21, x22, [sp, #16]\nstp x23, x24, [sp, #32]\n"
        "stp x25, x26, [sp, #48]\nstp x27, x28, [sp, #64]\nstp x29, x30, [sp, #80]\n"
        "stp d8, d9, [sp, #96]\nstp d10, d11, [sp, #112]\nstp d12, d13, [sp, #128]\nstp d14, d15, [sp, #144]\n"
        "mov x9, sp\nstr x9, [x0]\nmov sp, x1\n"
        "ldp x19, x20, [sp, #0]\nldp x21, x22, [sp, #16]\nldp x23, x24, [sp, #32]\n"
        "ldp x25, x26, [sp, #48]\nldp x27, x28, [sp, #64]\nldp x29, x30, [sp, #80]\n"
        "ldp d8, d9, [sp, #96]\nldp d10, d11, [sp, #112]\nldp d12, d13, [sp, #128]\nldp d14, d15, [sp, #144]\n"
        "add sp, sp, #160\nret\n");
#else
#error "The CUDA CPU layer supports x86-64 and ARM64 processors"
#endif

namespace cuda_cpu {

[[noreturn]] inline void die(const char *message) {
    std::fflush(stdout);
    std::fprintf(stderr, "CUDA CPU layer: %s\n", message);
    std::_Exit(1);
}

// -------------------------------------------------------------- the counters

struct Stats {
    std::atomic<long long> launches{0}, barriers{0}, bytes_to_device{0}, bytes_to_host{0}, allocated{0}, peak{0};
};
inline Stats &stats() {
    static Stats s;
    return s;
}
inline bool checking() {
    static const bool on = [] {
        const char *value = std::getenv("CUDA_CPU_CHECK");
        return value && *value && *value != '0';
    }();
    return on;
}

// --------------------------------------------------------- the device memory

struct Allocation {
    char *mapping;
    size_t mapped, usable, size;  // the last page (after `usable`) is never accessible
};

struct Memory {
    std::mutex lock;
    std::map<char *, Allocation> allocations;  // by the address the program sees

    // The allocation that holds `address`, or nullptr. One past the end counts too.
    const Allocation *find(const void *address) {
        char *p = (char *)address;
        auto it = allocations.upper_bound(p);
        if (it == allocations.begin()) return nullptr;
        --it;
        return p <= it->first + it->second.size ? &it->second : nullptr;
    }

    void protect(int mode) {
        for (auto &entry : allocations) mprotect(entry.second.mapping, entry.second.usable, mode);
    }
};
inline Memory &memory() {
    static Memory *m = new Memory;
    return *m;
}

inline std::atomic<bool> in_kernel{false};

inline void on_crash(int signal_number, siginfo_t *info, void *) {
    const char *message = "\nCUDA CPU layer: ";
    const char *why = "the program crashed (a bad pointer?)\n";
    char *address = (char *)info->si_addr;
    for (auto &entry : memory().allocations) {
        const Allocation &a = entry.second;
        if (address < a.mapping || address >= a.mapping + a.mapped) continue;
        why = in_kernel ? "a kernel read or wrote past the end of an allocation\n"
                        : "host code touched device memory. Copy it with cudaMemcpy first\n";
    }
    (void)!write(2, message, std::strlen(message));
    (void)!write(2, why, std::strlen(why));
    signal(signal_number, SIG_DFL);
    raise(signal_number);
}

inline void catch_crashes() {
    static const bool once = [] {
        struct sigaction action = {};
        action.sa_sigaction = on_crash;
        action.sa_flags = SA_SIGINFO;
        sigaction(SIGSEGV, &action, nullptr);
        sigaction(SIGBUS, &action, nullptr);
        return true;
    }();
    (void)once;
}

// While checking, device memory is only accessible inside kernels and copies.
struct Unlocked {
    Unlocked() { if (checking()) memory().protect(PROT_READ | PROT_WRITE); }
    ~Unlocked() { if (checking()) memory().protect(PROT_NONE); }
};

// --------------------------------------------------------------- the workers

constexpr size_t STACK_BYTES = 64 * 1024;
constexpr unsigned MAX_THREADS = 1024;

struct Fiber {
    void *sp = nullptr;
    uint3 idx{};
    bool done = false;
};

// Runs blocks, one at a time.
struct Worker {
    std::vector<Fiber> fibers;
    char *stacks = nullptr;
    void *home = nullptr;  // the scheduler's own stack pointer
    unsigned current = 0, count = 0, waiting = 0;
    const std::function<void()> *kernel = nullptr;

    void run_block(const std::function<void()> &body, dim3 block);
};
inline thread_local Worker *worker = nullptr;

inline void fiber_main() {
    Worker *w = worker;
    (*w->kernel)();
    w->fibers[w->current].done = true;
    cuda_cpu_switch(&w->fibers[w->current].sp, w->home);
    die("internal error: a finished fiber was resumed");
}

inline void barrier() {
    Worker *w = worker;
    if (!w) die("__syncthreads() only works inside a kernel");
    w->waiting++;
    cuda_cpu_switch(&w->fibers[w->current].sp, w->home);
}

inline void *new_stack(char *top) {
    void **sp = (void **)((uintptr_t)top & ~(uintptr_t)15);
#if defined(__x86_64__)
    *--sp = nullptr;             // keeps the stack aligned the way a call would
    *--sp = (void *)fiber_main;  // the return address
    for (int i = 0; i < 6; i++) *--sp = nullptr;
#else
    sp -= 20;
    std::fill(sp, sp + 20, nullptr);
    sp[11] = (void *)fiber_main;  // x30, the return address
#endif
    return sp;
}

inline void Worker::run_block(const std::function<void()> &body, dim3 block) {
    count = block.x * block.y * block.z;
    kernel = &body;
    if (!stacks) {
        stacks = (char *)mmap(nullptr, STACK_BYTES * MAX_THREADS, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
        if (stacks == MAP_FAILED) die("out of memory for thread stacks");
        fibers.resize(MAX_THREADS);
    }
    unsigned n = 0;
    for (unsigned z = 0; z < block.z; z++)
        for (unsigned y = 0; y < block.y; y++)
            for (unsigned x = 0; x < block.x; x++, n++)
                fibers[n] = Fiber{new_stack(stacks + STACK_BYTES * (n + 1)), {x, y, z}, false};
    unsigned alive = count;
    while (alive) {
        waiting = 0;
        for (current = 0; current < count; current++) {
            Fiber &f = fibers[current];
            if (f.done) continue;
            thread_idx = f.idx;
            cuda_cpu_switch(&home, f.sp);
            if (f.done) alive--;
        }
        if (waiting) stats().barriers++;
        if (waiting && alive != count)
            die("some threads of a block returned while others wait at __syncthreads(). "
                "Every thread of the block has to reach it");
    }
}

// ----------------------------------------------------------------- launching

struct Config {
    dim3 grid, block;
};
inline Config config(dim3 grid, dim3 block) { return {grid, block}; }

template <typename T>
inline void check_argument(const T &value) {
    if constexpr (std::is_pointer_v<T>)
        if (value && !memory().find((const void *)value))
            die("a kernel was launched with a pointer that isn't device memory. "
                "Kernels can only use memory from cudaMalloc");
}

inline void run_grid(Config c, const std::function<void()> &body) {
    unsigned long long threads = (unsigned long long)c.block.x * c.block.y * c.block.z;
    unsigned long long blocks = (unsigned long long)c.grid.x * c.grid.y * c.grid.z;
    if (threads == 0 || blocks == 0) die("a kernel was launched with an empty grid or block");
    if (threads > MAX_THREADS) die("a block can have at most 1024 threads");
    if (worker) die("kernels can't launch other kernels");
    stats().launches++;
    catch_crashes();
    std::lock_guard<std::mutex> guard(memory().lock);
    Unlocked unlocked;
    in_kernel = true;

    std::atomic<unsigned long long> next{0};
    auto work = [&] {
        static thread_local Worker mine;
        worker = &mine;
        block_dim = c.block;
        grid_dim = c.grid;
        for (unsigned long long b; (b = next++) < blocks;) {
            block_idx = {unsigned(b % c.grid.x), unsigned(b / c.grid.x % c.grid.y), unsigned(b / c.grid.x / c.grid.y)};
            mine.run_block(body, c.block);
        }
        worker = nullptr;
    };

    // The cores wait for the next launch: starting threads every time is slow.
    struct Pool {
        std::mutex lock;
        std::condition_variable wake, finished;
        std::function<void()> job;
        unsigned long long generation = 0;
        unsigned busy = 0, size = 0;
        Pool() {
            size = std::max(1u, std::thread::hardware_concurrency()) - 1;
            for (unsigned i = 0; i < size; i++)
                std::thread([this] {
                    for (unsigned long long seen = 0;;) {
                        std::unique_lock<std::mutex> l(lock);
                        wake.wait(l, [&] { return generation != seen; });
                        seen = generation;
                        l.unlock();
                        job();
                        l.lock();
                        if (--busy == 0) finished.notify_one();
                    }
                }).detach();
        }
        void run(const std::function<void()> &f) {
            {
                std::lock_guard<std::mutex> l(lock);
                job = f;
                busy = size;
                generation++;
            }
            wake.notify_all();
            f();
            std::unique_lock<std::mutex> l(lock);
            finished.wait(l, [&] { return busy == 0; });
        }
    };
    static Pool *pool = new Pool;
    if (blocks == 1) work();
    else pool->run(work);
    in_kernel = false;
}

// build.sh turns kernel<<<grid, block>>>(a, b) into
// cuda_cpu::launch(cuda_cpu::config(grid, block), [](auto... args) { kernel(args...); })(a, b)
template <typename F>
auto launch(Config c, F kernel) {
    return [c, kernel](auto... args) {
        (check_argument(args), ...);
        run_grid(c, [&] { kernel(args...); });
    };
}

}  // namespace cuda_cpu

// ------------------------------------------------------------------- the API

typedef int cudaError_t;
enum { cudaSuccess = 0, cudaErrorInvalidValue = 1, cudaErrorMemoryAllocation = 2 };
enum cudaMemcpyKind { cudaMemcpyHostToHost, cudaMemcpyHostToDevice, cudaMemcpyDeviceToHost, cudaMemcpyDeviceToDevice, cudaMemcpyDefault };

inline const char *cudaGetErrorString(cudaError_t error) {
    return error == cudaSuccess ? "no error" : error == cudaErrorMemoryAllocation ? "out of memory" : "invalid argument";
}
inline cudaError_t cudaGetLastError() { return cudaSuccess; }
inline cudaError_t cudaDeviceSynchronize() { return cudaSuccess; }

template <typename T>
cudaError_t cudaMalloc(T **pointer, size_t bytes) {
    using namespace cuda_cpu;
    if (!pointer) return cudaErrorInvalidValue;
    if (bytes == 0) { *pointer = nullptr; return cudaSuccess; }
    catch_crashes();
    size_t page = (size_t)sysconf(_SC_PAGESIZE), usable = (bytes + page - 1) / page * page;
    char *mapping = (char *)mmap(nullptr, usable + page, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (mapping == MAP_FAILED) return cudaErrorMemoryAllocation;
    mprotect(mapping + usable, page, PROT_NONE);
    // New GPU memory holds garbage, not zeros. This is a NaN in every float.
    if (checking()) std::memset(mapping, 0xff, usable);
    // While checking, the allocation ends right at the forbidden page.
    char *start = checking() ? mapping + (usable - bytes) / 8 * 8 : mapping;
    std::lock_guard<std::mutex> guard(memory().lock);
    memory().allocations[start] = {mapping, usable + page, usable, bytes};
    if (checking()) mprotect(mapping, usable, PROT_NONE);
    long long now = stats().allocated += (long long)bytes;
    if (now > stats().peak) stats().peak = now;
    *pointer = (T *)start;
    return cudaSuccess;
}

inline cudaError_t cudaFree(void *pointer) {
    using namespace cuda_cpu;
    if (!pointer) return cudaSuccess;
    std::lock_guard<std::mutex> guard(memory().lock);
    auto it = memory().allocations.find((char *)pointer);
    if (it == memory().allocations.end()) die("cudaFree got a pointer that didn't come from cudaMalloc");
    stats().allocated -= (long long)it->second.size;
    munmap(it->second.mapping, it->second.mapped);
    memory().allocations.erase(it);
    return cudaSuccess;
}

inline cudaError_t cudaMemcpy(void *to, const void *from, size_t bytes, cudaMemcpyKind kind) {
    using namespace cuda_cpu;
    if (bytes == 0) return cudaSuccess;
    catch_crashes();
    std::lock_guard<std::mutex> guard(memory().lock);
    auto side = [&](const void *p, bool device, const char *which) {
        const Allocation *a = memory().find(p);
        if (device != (a != nullptr)) {
            char text[200];
            std::snprintf(text, sizeof text, "cudaMemcpy: the %s should be %s memory, but it's %s memory",
                          which, device ? "device" : "host", device ? "host" : "device");
            die(text);
        }
        if (a) {
            auto it = memory().allocations.upper_bound((char *)p);
            --it;
            if ((char *)p + bytes > it->first + it->second.size) die("cudaMemcpy: the copy is larger than the device allocation");
        }
    };
    if (kind != cudaMemcpyDefault) {
        side(to, kind == cudaMemcpyHostToDevice || kind == cudaMemcpyDeviceToDevice, "destination");
        side(from, kind == cudaMemcpyDeviceToHost || kind == cudaMemcpyDeviceToDevice, "source");
    }
    if (kind == cudaMemcpyHostToDevice) stats().bytes_to_device += (long long)bytes;
    if (kind == cudaMemcpyDeviceToHost) stats().bytes_to_host += (long long)bytes;
    Unlocked unlocked;
    std::memcpy(to, from, bytes);
    return cudaSuccess;
}

inline cudaError_t cudaMemset(void *pointer, int value, size_t bytes) {
    using namespace cuda_cpu;
    std::lock_guard<std::mutex> guard(memory().lock);
    if (!memory().find(pointer)) die("cudaMemset needs device memory");
    Unlocked unlocked;
    std::memset(pointer, value, bytes);
    return cudaSuccess;
}

// For the tester: writes the counters to the file named by CUDA_CPU_STATS when the program ends.
namespace cuda_cpu {
inline void write_stats() {
    const char *path = std::getenv("CUDA_CPU_STATS");
    if (!path || !*path) return;
    if (FILE *f = std::fopen(path, "w")) {
        Stats &s = stats();
        std::fprintf(f, "{\"launches\": %lld, \"barriers\": %lld, \"bytes_to_device\": %lld, \"bytes_to_host\": %lld, \"peak\": %lld}\n",
                     s.launches.load(), s.barriers.load(), s.bytes_to_device.load(), s.bytes_to_host.load(), s.peak.load());
        std::fclose(f);
    }
}
inline const int stats_at_exit = (stats(), std::atexit(write_stats));
}  // namespace cuda_cpu
