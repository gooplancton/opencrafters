// The program that the tester runs with the player's allocator:
//
//   your_program.sh driver <scenario> <seed>
//
// Every scenario runs in a new process, so memory use starts from zero.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <elf.h>
#include <errno.h>
#include <fcntl.h>
#include <malloc.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/user.h>
#include <sys/wait.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>
#include <sys/ptrace.h>
#include <linux/ptrace.h>

#include "harness.h"
#include "sim.h"

// In place, without memory of its own (qsort may call malloc).
static void sort_words(uintptr_t *a, size_t n);
#include "maps.h"

#define COUNT(a) (sizeof(a) / sizeof *(a))

// Fails if memory use grew by more than `limit` MiB since `before`.
static void expect_growth(long before, long limit, const char *hint) {
    long grown = rss() - before;
    if (grown > limit * MIB)
        fail("The process uses %.1f MiB more memory than before, expected at most %ld MiB. %s", mib(grown), limit, hint);
    success("✓ Memory use grew by %.1f MiB (limit: %ld MiB)", mib(grown), limit);
}

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

// ===== Base stages

static void fresh_blocks(void) {
    static const size_t sizes[] = {1, 8, 16, 24, 100, 1000, 4096, 5000, 65536, 1000000};
    need("malloc");
    static struct block blocks[400];
    info("Allocating %zu blocks of 1 byte to 1 MB", COUNT(blocks));
    for (size_t i = 0; i < COUNT(blocks); i++) {
        size_t size = i < COUNT(sizes) ? sizes[i] : between(1, below(4) ? 500 : 20000);
        DOING("malloc", 0, size, 0);
        void *p = malloc(size);
        doing.call = NULL;
        check_pointer("malloc", p, size, 16);
        blocks[i] = (struct block){p, size, next_id++ * 1000003};
        check_overlap(blocks, i, &blocks[i]);
        fill(&blocks[i]);
        if (i < COUNT(sizes))
            success("✓ malloc(%zu) = %p", size, p);
    }
    for (size_t i = 0; i < COUNT(blocks); i++)
        check(&blocks[i]);
    success("✓ No block overlaps another, and all can be written to");
    errno = 0;
    DOING("malloc", 0, 1ul << 60, 0);
    void *p = malloc(1ul << 60);
    doing.call = NULL;
    if (p)
        fail("malloc(%lu) returned %p, but no computer has that much memory: expected NULL", 1ul << 60, p);
    if (errno != ENOMEM)
        fail("malloc(%lu) returned NULL, but errno is %d: expected ENOMEM (%d)", 1ul << 60, errno, ENOMEM);
    success("✓ malloc(%lu) = NULL, with errno ENOMEM", 1ul << 60);
}

static void bump_calls(void) {
    for (int i = 0; i < 10; i++)
        checked_malloc(32);
    measure_begin();
    for (int i = 0; i < 10000; i++)
        *(char *)checked_malloc(32) = 1;
    measure_end();
}

static void bump(void) {
    enum { N = 100000 };
    struct block *blocks = map_pages(N * sizeof *blocks);
    for (int i = 0; i < N; i++) // so that the array itself doesn't count
        blocks[i].id = 1;
    info("Allocating 100,000 blocks of 32 bytes");
    long before = rss();
    for (int i = 0; i < N; i++)
        blocks[i] = new_block(32);
    for (int i = 0; i < N; i++)
        check(&blocks[i]);
    expect_growth(before, 8, "Do small blocks share pages?");
    info("Allocating 20,000 blocks of random sizes, and a few of 5 MiB");
    for (int i = 0; i < 20000; i++)
        blocks[i] = new_block(i % 5000 == 4999 ? 5 * MIB : between(1, 1000));
    for (int i = 0; i < 20000; i++)
        check(&blocks[i]);
    success("✓ All blocks keep their contents");
    info("Counting the system calls of 10,000 times malloc(32)");
    run_traced(bump_calls, SYSCALLS, 0);
    if (trace->syscalls > 50) {
        show_syscalls();
        fail("10,000 calls to malloc(32) made %s system calls, expected at most 50", num(trace->syscalls));
    }
    success("✓ %ld system calls (limit: 50)", trace->syscalls);
}

static void reuse(void) {
    need("free");
    DOING("free", 0, 0, 0);
    free(NULL);
    success("✓ free(NULL) does nothing");
    long before = rss();
    info("Running 1,000,000 times: malloc(100), then free");
    for (int i = 0; i < 1000000; i++) {
        char *p = checked_malloc(100);
        memset(p, i, 100);
        checked_free(p);
    }
    expect_growth(before, 8, "Does malloc use freed blocks again?");

    static struct block live[1000];
    static const size_t sizes[] = {24, 100, 700};
    before = rss();
    info("Keeping 1,000 blocks in use, and replacing a random one 500,000 times");
    for (int i = 0; i < 500000; i++) {
        struct block *b = &live[below(COUNT(live))];
        if (b->p) {
            check(b);
            checked_free(b->p);
        }
        *b = new_block(sizes[below(3)]);
    }
    for (size_t i = 0; i < COUNT(live); i++)
        check(&live[i]);
    success("✓ All blocks keep their contents until they're freed");
    expect_growth(before, 8, "Does malloc use freed blocks again?");
    size_t huge[] = {SIZE_MAX, SIZE_MAX - 8, SIZE_MAX - 15, SIZE_MAX - 4096, (size_t)PTRDIFF_MAX + 1};
    for (size_t i = 0; i < COUNT(huge); i++) {
        DOING("malloc", 0, huge[i], 0);
        errno = 0;
        void *p = malloc(huge[i]);
        doing.call = NULL;
        if (p || errno != ENOMEM)
            fail("malloc(%zu) returned %p with errno %d, expected NULL with ENOMEM. Does adding the size of your header overflow?", huge[i], p, errno);
    }
    success("✓ malloc(SIZE_MAX) = NULL, with errno ENOMEM");
}

static void split(void) {
    enum { SMALL = 30000 };
    struct block *blocks = map_pages(200000 * sizeof *blocks);
    for (int i = 0; i < 200000; i++)
        blocks[i].id = 1;
    long before = rss();
    info("Using and freeing one block of 32 MiB, then allocating 30,000 blocks of 1,000 bytes");
    struct block big = new_block(32 * MIB);
    checked_free(big.p);
    for (int i = 0; i < SMALL; i++)
        blocks[i] = new_block(1000);
    for (int i = 0; i < SMALL; i++)
        check(&blocks[i]);
    expect_growth(before, 42, "The small blocks fit in the free 32 MiB block.");
}

static void split_small(void) {
    enum { OLD = 20000, NEW = 150000 };
    struct block *blocks = map_pages(NEW * sizeof *blocks);
    for (int i = 0; i < NEW; i++)
        blocks[i].id = 1;
    long before = rss();
    info("Allocating and freeing 20,000 blocks of 1,000 bytes, then allocating 150,000 blocks of 100 bytes");
    for (int i = 0; i < OLD; i++)
        blocks[i] = new_block(1000);
    for (int i = 0; i < OLD; i++) {
        check(&blocks[i]);
        checked_free(blocks[i].p);
    }
    for (int i = 0; i < NEW; i++)
        blocks[i] = new_block(100);
    for (int i = 0; i < NEW; i++)
        check(&blocks[i]);
    expect_growth(before, 27, "Eight blocks of 100 bytes fit in a free block of 1,000.");
}

static void merge(int order) {
    enum { SMALL = 400000, LARGE = 120 };
    struct block *blocks = map_pages(SMALL * sizeof *blocks);
    for (int i = 0; i < SMALL; i++)
        blocks[i].id = 1;
    long before = rss();
    for (int i = 0; i < SMALL; i++)
        blocks[i] = new_block(64);
    if (order == 1)
        for (int i = 0; i < SMALL / 2; i++) {
            struct block t = blocks[i];
            blocks[i] = blocks[SMALL - 1 - i];
            blocks[SMALL - 1 - i] = t;
        }
    if (order == 2)
        SHUFFLE(blocks, SMALL);
    for (int i = 0; i < SMALL; i++) {
        check(&blocks[i]);
        checked_free(blocks[i].p);
    }
    for (int i = 0; i < LARGE; i++)
        blocks[i] = new_block(200000);
    for (int i = 0; i < LARGE; i++)
        check(&blocks[i]);
    expect_growth(before, 46, "Do free neighbors become one large block?");
}
#define MERGE_INFO "Allocating 400,000 blocks of 64 bytes, freeing them %s, then allocating 120 blocks of 200,000 bytes"
static void merge_forward(void) { info(MERGE_INFO, "from first to last"); merge(0); }
static void merge_backward(void) { info(MERGE_INFO, "from last to first"); merge(1); }
static void merge_random(void) { info(MERGE_INFO, "in random order"); merge(2); }

static void zeroed(void) {
    need("calloc");
    info("Filling blocks with garbage, freeing them, and calling calloc");
    for (int round = 0; round < 3000; round++) {
        void *old[8];
        size_t count = between(1, 100), size = round % 50 ? between(1, 200) : between(1, 5000);
        for (int i = 0; i < 8; i++)
            memset(old[i] = checked_malloc(count * size), 0xaa, count * size);
        for (int i = 0; i < 8; i++)
            checked_free(old[i]);
        for (int i = 0; i < 8; i++) {
            DOING("calloc", 0, count, size);
            unsigned char *p = old[i] = calloc(count, size);
            doing.call = NULL;
            check_pointer("calloc", p, count * size, 16);
            for (size_t k = 0; k < count * size; k++)
                if (p[k])
                    fail("Byte %zu of calloc(%zu, %zu) is 0x%02x, expected 0", k, count, size, p[k]);
            memset(p, 0xbb, count * size);
        }
        for (int i = 0; i < 8; i++)
            checked_free(old[i]);
    }
    success("✓ calloc always returns zeros");
    size_t pairs[][2] = {{1ul << 32, 1ul << 32}, {(1ul << 63) + 1, 2}, {SIZE_MAX, SIZE_MAX}, {SIZE_MAX / 16 + 2, 16}, {1ul << 60, 1}};
    for (size_t i = 0; i < COUNT(pairs); i++) {
        DOING("calloc", 0, pairs[i][0], pairs[i][1]);
        errno = 0;
        void *p = calloc(pairs[i][0], pairs[i][1]);
        doing.call = NULL;
        if (p || errno != ENOMEM)
            fail("calloc(%zu, %zu) returned %p with errno %d, expected NULL with ENOMEM. Does the multiplication overflow?", pairs[i][0], pairs[i][1], p, errno);
        success("✓ calloc(%zu, %zu) = NULL, with errno ENOMEM", pairs[i][0], pairs[i][1]);
    }
}

static void zeroed_untouched(void) {
    info("Calling calloc(1, 256 MiB) without using the block");
    long before = rss();
    DOING("calloc", 0, 1, 256 * MIB);
    volatile char *p = calloc(1, 256 * MIB);
    doing.call = NULL;
    check_pointer("calloc", (void *)p, 256 * MIB, 16);
    if (p[0] || p[100 * MIB] || p[256 * MIB - 1])
        fail("calloc(1, 256 MiB) returned a block with bytes that aren't 0");
    expect_growth(before, 8, "New pages from the operating system are already zero: writing zeros to them makes them use memory.");
}

static struct block resized(struct block b, size_t size) {
    DOING("realloc", b.p, size, 0);
    unsigned char *p = realloc(b.p, size);
    doing.call = NULL;
    check_pointer("realloc", p, size, 16);
    size_t kept = b.size < size ? b.size : size;
    b.p = p;
    long at = wrong_byte(&b, kept);
    if (at >= 0)
        fail("realloc from %zu to %zu bytes lost data: byte %ld is different", b.size, size, at);
    b.size = size;
    fill(&b);
    return b;
}

static void resize(void) {
    need("realloc");
    DOING("realloc", NULL, 100, 0);
    struct block first = {realloc(NULL, 100), 100, 5};
    doing.call = NULL;
    check_pointer("realloc(NULL)", first.p, 100, 16);
    fill(&first);
    success("✓ realloc(NULL, 100) works like malloc(100)");
    first = resized(first, 5000);
    success("✓ Growing from 100 to 5,000 bytes keeps the first 100");
    first = resized(first, 10);
    success("✓ Shrinking to 10 bytes keeps those 10");
    DOING("realloc", first.p, 1ul << 60, 0);
    errno = 0;
    void *p = realloc(first.p, 1ul << 60);
    doing.call = NULL;
    if (p || errno != ENOMEM)
        fail("realloc to %lu bytes returned %p with errno %d, expected NULL with ENOMEM", 1ul << 60, p, errno);
    check(&first);
    success("✓ When realloc fails, the old block is still there");

    static struct block live[300];
    info("Resizing random blocks 100,000 times");
    long before = rss();
    for (int i = 0; i < 100000; i++) {
        struct block *b = &live[below(COUNT(live))];
        if (!b->p)
            *b = new_block(random_size() / 8 + 1);
        else {
            check(b);
            *b = resized(*b, random_size() / 8 + 1);
        }
    }
    for (size_t i = 0; i < COUNT(live); i++)
        check(&live[i]);
    success("✓ All blocks keep their contents");
    expect_growth(before, 16, "Does realloc free the old block when it moves the data?");

    info("Growing one block from 16 to 100,000 bytes, 16 bytes at a time");
    struct block b = new_block(16);
    int moves = 0;
    for (size_t size = 32; size <= 100000; size += 16) {
        void *old = b.p;
        b = resized(b, size);
        moves += b.p != old;
    }
    if (moves > 200)
        fail("The block moved %s times, expected at most 200. Can it grow in place when there's free memory after it?", num(moves));
    success("✓ The block moved %d times (limit: 200)", moves);
}

static void alignment(void) {
    need("aligned_alloc"), need("posix_memalign"), need("memalign"), need("malloc_usable_size");
    static struct block live[400];
    info("Allocating blocks aligned to 16 bytes, 32 bytes ... 4 MiB");
    long before = rss();
    for (int i = 0; i < 40000; i++) {
        struct block *b = &live[below(COUNT(live))];
        if (b->p) {
            check(b);
            if (below(4) == 0) {
                *b = resized(*b, between(1, 3000));
                continue;
            }
            checked_free(b->p);
        }
        size_t align = 16ul << (below(20) ? below(9) : below(19)), size = random_size() / 4 + 1;
        void *p = NULL;
        const char *call;
        switch (below(3)) {
        case 0:
            size = (size + align - 1) & ~(align - 1);
            DOING(call = "aligned_alloc", 0, align, size);
            p = aligned_alloc(align, size);
            break;
        case 1:
            DOING(call = "memalign", 0, align, size);
            p = memalign(align, size);
            break;
        default:
            DOING(call = "posix_memalign", 0, align, size);
            int error = posix_memalign(&p, align, size);
            if (error)
                fail("posix_memalign(&p, %zu, %zu) returned %d, expected 0", align, size, error);
        }
        doing.call = NULL;
        check_pointer(call, p, size, align);
        b->p = p, b->size = size, b->id = next_id++ * 1000003;
        check_overlap(live, COUNT(live), b);
        fill(b);
    }
    for (size_t i = 0; i < COUNT(live); i++)
        if (live[i].p) {
            check(&live[i]);
            checked_free(live[i].p);
        }
    success("✓ All blocks are aligned, don't overlap, and can be resized and freed");
    expect_growth(before, 40, "Do aligned blocks get reused after free?");

    void *p = (void *)0x1234;
    size_t bad[] = {0, 3, 4, 24, 100};
    for (size_t i = 0; i < COUNT(bad); i++) {
        DOING("posix_memalign", 0, bad[i], 100);
        int error = posix_memalign(&p, bad[i], 100);
        doing.call = NULL;
        if (error != EINVAL || p != (void *)0x1234)
            fail("posix_memalign(&p, %zu, 100) returned %d and set p to %p: expected EINVAL (%d) and an unchanged p", bad[i], error, p, EINVAL);
    }
    success("✓ posix_memalign returns EINVAL for alignments that aren't a power of two and a multiple of 8");

    if (malloc_usable_size(NULL) != 0)
        fail("malloc_usable_size(NULL) should be 0");
    for (int i = 0; i < 2000; i++) {
        size_t size = random_size();
        struct block a = new_block(size), b = new_block(size);
        DOING("malloc_usable_size", a.p, 0, 0);
        size_t usable = malloc_usable_size(a.p);
        doing.call = NULL;
        if (usable < size)
            fail("malloc_usable_size of a block of %zu bytes is %zu", size, usable);
        a.size = usable;
        fill(&a);
        check(&b);
        check(&a);
        checked_free(a.p);
        checked_free(b.p);
    }
    success("✓ Programs can use all bytes that malloc_usable_size reports");
}

#define HOLES 50
static void search_calls(void) {
    measure_begin();
    for (int i = 0; i < HOLES; i++)
        *(char *)malloc(2000) = 1;
    measure_end();
}

static void search(void) {
    enum { N = 40000 };
    static void *blocks[N], *holes[HOLES];
    info("Leaving 50 free blocks of 2,000 bytes, and 20,000 of 16 to 480 bytes, each between blocks in use");
    for (int i = 0; i < N; i++) {
        blocks[i] = checked_malloc(between(16, 480));
        if (i % (N / HOLES) == 0)
            holes[i / (N / HOLES)] = checked_malloc(2000);
    }
    for (int i = 0; i < HOLES; i++)
        checked_free(holes[i]);
    for (int i = 1; i < N - 1; i += 2)
        if ((i + 1) % (N / HOLES)) // don't merge with a hole
            checked_free(blocks[i]);
    info("Counting the instructions of 50 times malloc(2000)");
    long limit = HOLES * 1000;
    run_traced(search_calls, STEPS, limit * 3);
    if (trace->steps > limit)
        fail("malloc takes %s%s instructions on average, expected at most 1,000. Does it look at blocks that are too small?",
             trace->steps > limit * 3 ? "more than " : "", num(trace->steps / HOLES));
    success("✓ %s instructions on average (limit: 1,000)", num(trace->steps / HOLES));
}

static void large(void) {
    long before = rss();
    info("Using and freeing blocks of 1 to 64 MiB");
    static struct block blocks[7];
    for (int i = 0; i < 7; i++)
        blocks[i] = new_block(MIB << i);
    success("✓ The blocks use %.0f MiB", mib(rss() - before));
    for (int i = 0; i < 7; i++) {
        check(&blocks[i]);
        checked_free(blocks[i].p);
    }
    expect_growth(before, 12, "The memory of large blocks should go back to the operating system.");
    info("Allocating and freeing 16 MiB 10,000 times");
    long mapped_before = mapped();
    for (int i = 0; i < 10000; i++) {
        char *p = checked_malloc(16 * MIB);
        p[0] = p[16 * MIB - 1] = 1;
        checked_free(p);
    }
    long grown = mapped() - mapped_before;
    if (grown > 1024 * MIB)
        fail("The address space grew by %s MiB, expected at most 1,024. Is some of each mapping left behind?", num(grown / MIB));
    success("✓ The address space didn't grow");
}

#define THREADS 6
static struct { pthread_mutex_t lock; struct block b; } mailbox[64];

static void *thread_work(void *arg) {
    seed = (uintptr_t)arg;
    next_id = seed % 100000 * 1000000;
    struct block live[100] = {0};
    for (int i = 0; i < 60000; i++) {
        struct block *b = &live[below(100)];
        if (b->p && below(3) == 0) { // swap with another thread
            int slot = below(64);
            pthread_mutex_lock(&mailbox[slot].lock);
            struct block t = mailbox[slot].b;
            mailbox[slot].b = *b;
            *b = t;
            pthread_mutex_unlock(&mailbox[slot].lock);
        } else if (b->p && below(8) == 0) {
            *b = resized(*b, random_size() / 8 + 1);
        } else {
            if (b->p) {
                check(b);
                checked_free(b->p);
            }
            *b = new_block(random_size() / 8 + 1);
        }
    }
    for (int i = 0; i < 100; i++)
        if (live[i].p) {
            check(&live[i]);
            checked_free(live[i].p);
        }
    return NULL;
}

static void start(pthread_t *t, void *(*f)(void *), void *arg) {
    if (pthread_create(t, NULL, f, arg))
        fail("The tester couldn't create a thread");
}

static void threads(void) {
    pthread_t t[THREADS];
    info("%d threads allocate, resize and free, and hand blocks to each other", THREADS);
    for (int i = 0; i < 64; i++)
        pthread_mutex_init(&mailbox[i].lock, NULL);
    long before = rss();
    for (int i = 0; i < THREADS; i++)
        start(&t[i], thread_work, (void *)(uintptr_t)(rnd() | 1));
    for (int i = 0; i < THREADS; i++)
        pthread_join(t[i], NULL);
    for (int i = 0; i < 64; i++)
        if (mailbox[i].b.p) {
            check(&mailbox[i].b);
            checked_free(mailbox[i].b.p);
        }
    success("✓ All blocks keep their contents");
    expect_growth(before, 48, "Do freed blocks get reused?");
}

static volatile int stop_threads;
static void *churn(void *arg) {
    (void)arg;
    while (!stop_threads)
        for (size_t size = 16; size < 100000; size = size * 3 / 2)
            free(malloc(size));
    return NULL;
}

static void forks(void) {
    info("Forking 200 times while 3 other threads allocate");
    pthread_t t[3];
    for (int i = 0; i < 3; i++)
        start(&t[i], churn, NULL);
    for (int i = 0; i < 200; i++) {
        pid_t pid = fork();
        if (pid == 0) {
            signal(SIGALRM, SIG_DFL);
            alarm(3);
            for (size_t size = 16; size < 100000; size = size * 3 / 2)
                free(malloc(size));
            _exit(0);
        }
        int status;
        waitpid(pid, &status, 0);
        if (WIFSIGNALED(status) && WTERMSIG(status) == SIGALRM)
            fail("After fork number %d, malloc never returned in the child process. Did another thread hold your lock during the fork?", i + 1);
        if (!WIFEXITED(status) || WEXITSTATUS(status))
            _exit(1);
    }
    stop_threads = 1;
    success("✓ malloc works in all child processes");
}

// ===== Locality

struct node { struct node *next; };

static void hot_and_cold(void) {
    enum { N = 2000 };
    static struct node *nodes[N];
    info("Building a linked list of %d nodes of 48 bytes, with a block of 2,000 bytes allocated after each one", N);
    for (int i = 0; i < N; i++) {
        nodes[i] = checked_malloc(48);
        *(char *)checked_malloc(2000) = 1;
        if (i)
            nodes[i - 1]->next = nodes[i];
    }
    for (int pass = 0; pass < 10; pass++)
        for (int i = 0; i < N; i++)
            sim_touch(nodes[i]);
    info("Walking through the list 10 times");
    if (sim.tlb_misses > 200)
        fail("%s TLB misses in %s steps, expected at most 200. Are the small nodes spread over many pages?", num(sim.tlb_misses), num(sim.accesses));
    success("✓ %ld TLB misses in %s steps (limit: 200)", sim.tlb_misses, num(sim.accesses));
}

static int compare_words(const void *a, const void *b) {
    uintptr_t x = *(const uintptr_t *)a, y = *(const uintptr_t *)b;
    return (x > y) - (x < y);
}

static void sort_words(uintptr_t *a, size_t n) {
    for (size_t start = n / 2, end = n; end > 1;) {
        if (start > 0)
            start--;
        else {
            uintptr_t t = a[--end];
            a[end] = a[0], a[0] = t;
        }
        for (size_t root = start, child; (child = 2 * root + 1) < end; root = child) {
            child += child + 1 < end && compare_words(&a[child], &a[child + 1]) < 0;
            if (a[root] >= a[child])
                break;
            uintptr_t t = a[root];
            a[root] = a[child], a[child] = t;
        }
    }
}

static size_t distinct(uintptr_t *a, size_t n) {
    sort_words(a, n);
    size_t count = 0;
    for (size_t i = 0; i < n; i++)
        count += i == 0 || a[i] != a[i - 1];
    return count;
}

static void dense(void) {
    enum { N = 100000 };
    uintptr_t *lines = map_pages(2 * N * sizeof *lines);
    static const struct { size_t size; long limit; } cases[] = {{16, 26500}, {32, 53000}, {48, 80000}, {64, 103000}};
    for (size_t c = 0; c < COUNT(cases); c++) {
        size_t size = cases[c].size;
        for (int i = 0; i < N; i++) {
            char *p = checked_malloc(size);
            lines[2 * i] = (uintptr_t)p / 64;
            lines[2 * i + 1] = (uintptr_t)(p + size - 1) / 64;
        }
        long used = distinct(lines, 2 * N);
        if (used > cases[c].limit)
            fail("100,000 blocks of %zu bytes are spread over %s cache lines, expected at most %s", size, num(used), num(cases[c].limit));
        success("✓ 100,000 blocks of %zu bytes use %s cache lines (limit: %s)", size, num(used), num(cases[c].limit));
    }
}

static void scramble(int keep_half) {
    enum { N = 200000, LIST = 40000 };
    struct node **nodes = map_pages(N * sizeof *nodes);
    for (int i = 0; i < N; i++)
        nodes[i] = checked_malloc(32);
    SHUFFLE(nodes, N);
    for (int i = 0; i < (keep_half ? N / 2 : N); i++)
        checked_free(nodes[i]);
    for (int i = 0; i < LIST; i++)
        nodes[i] = checked_malloc(32);
    for (int i = 0; i < LIST; i++)
        sim_touch(nodes[i]);
    long cache_limit = LIST * (keep_half ? 9 : 6) / 10, tlb_limit = LIST / 20;
    if (sim.tlb_misses > tlb_limit)
        fail("%s TLB misses in %s steps, expected at most %s. Do new blocks jump back and forth through memory?", num(sim.tlb_misses), num(LIST), num(tlb_limit));
    success("✓ %s TLB misses in %s steps (limit: %s)", num(sim.tlb_misses), num(LIST), num(tlb_limit));
    if (sim.cache_misses > cache_limit)
        fail("%s cache misses in %s steps, expected at most %s. Do neighbors in the list share cache lines?", num(sim.cache_misses), num(LIST), num(cache_limit));
    success("✓ %s cache misses in %s steps (limit: %s)", num(sim.cache_misses), num(LIST), num(cache_limit));
}
static void scramble_all(void) {
    info("Freeing 200,000 blocks of 32 bytes in random order, then building a list of 40,000 nodes");
    scramble(0);
}
static void scramble_half(void) {
    info("The same, but half of the 200,000 blocks stay in use");
    scramble(1);
}

static void coloring(void) {
    static const struct { size_t size; int count; const char *name; } cases[] = {
        {1024, 256, "1 KiB"}, {4096, 256, "4 KiB"}, {16384, 128, "16 KiB"}, {262144, 64, "256 KiB"}, {1048576, 64, "1 MiB"}};
    static char *buffers[256];
    for (size_t c = 0; c < COUNT(cases); c++) {
        int n = cases[c].count;
        for (int i = 0; i < n; i++)
            buffers[i] = checked_malloc(cases[c].size);
        sim_reset();
        for (int i = 0; i < n; i++)
            sim_touch(buffers[i]);
        sim_restart();
        for (int pass = 0; pass < 10; pass++)
            for (int i = 0; i < n; i++)
                sim_touch(buffers[i]);
        long limit = sim.accesses / 10;
        if (sim.cache_misses > limit)
            fail("Reading the first bytes of %d buffers of %s over and over: %s cache misses in %s reads, expected at most %s, because %d lines fit in the cache",
                 n, cases[c].name, num(sim.cache_misses), num(sim.accesses), num(limit), n);
        success("✓ %d buffers of %s: %ld cache misses in %s reads (limit: %ld)", n, cases[c].name, sim.cache_misses, num(sim.accesses), limit);
    }
}

// ===== Huge pages

static long anon_huge(void) {
    static char text[8192];
    int fd = open("/proc/self/smaps_rollup", O_RDONLY);
    if (fd < 0)
        return 0;
    ssize_t n = read(fd, text, sizeof text - 1);
    close(fd);
    char *at = n > 0 ? strstr(text, "AnonHugePages:") : NULL;
    return at ? strtol(at + 14, NULL, 10) * 1024 : 0;
}

static void huge_pages(void) {
    enum { N = 500000, READS = 2000000 };
    info("Allocating 500,000 blocks of 64 bytes (31 MiB), and reading them in random order");
    struct node **nodes = map_pages(N * sizeof *nodes);
    for (int i = 0; i < N; i++) {
        nodes[i] = checked_malloc(64);
        nodes[i]->next = NULL;
    }
    sim_load_huge_ranges();
    for (int i = 0; i < READS / 4; i++)
        sim_touch(nodes[below(N)]);
    if (sim.tlb_misses > sim.accesses / 100) {
        int huge = 0;
        for (int i = 0; i < N; i += 100)
            huge += is_huge((uintptr_t)nodes[i]);
        detail("%.0f%% of the blocks are in memory that can use huge pages.", huge * 100.0 / (N / 100));
        fail("%s TLB misses in %s reads, expected at most %s", num(sim.tlb_misses), num(sim.accesses), num(sim.accesses / 100));
    }
    success("✓ %s TLB misses in %s reads (limit: %s)", num(sim.tlb_misses), num(sim.accesses), num(sim.accesses / 100));
    long real = anon_huge();
    if (real)
        info("The kernel gave this process %.0f MiB in huge pages", mib(real));
    else
        info("The kernel gave this process no huge pages: they may be turned off on this machine");
}

static void chase(void) { // timing only
    enum { N = 500000 };
    struct node **nodes = map_pages(N * sizeof *nodes);
    for (int i = 0; i < N; i++)
        nodes[i] = malloc(64);
    SHUFFLE(nodes, N);
    for (int i = 0; i < N; i++)
        nodes[i]->next = nodes[(i + 1) % N];
    struct node *n = nodes[0];
    double best = 1;
    for (int round = 0; round < 3; round++) {
        double t = now();
        for (int i = 0; i < N * 2; i++)
            n = n->next;
        t = (now() - t) / (N * 2);
        best = t < best ? t : best;
    }
    if (!n)
        _exit(1);
    printf("%.2f\n", best * 1e9);
}

// Allocates many blocks and frees most of them, more in some places than in others.
static int thin_out(void **live, int peak, int group, int percent) {
    int n = 0;
    for (int i = 0; i < peak; i++)
        live[i] = checked_malloc(64);
    for (int g = 0; g < peak; g += group) {
        size_t keep = below(2 * percent + 1);
        for (int i = g; i < g + group; i++)
            if (below(100) < keep)
                live[n++] = live[i];
            else
                checked_free(live[i]);
    }
    return n;
}

static void pack(void) {
    enum { PEAK = 400000 };
    void **live = map_pages(PEAK * sizeof *live);
    uintptr_t *where = map_pages(PEAK * sizeof *where);
    info("Allocating 400,000 blocks of 64 bytes, then freeing about 85%% of them, more in some places than in others");
    int n = thin_out(live, PEAK, 500, 15);
    for (int i = 0; i < n; i++)
        where[i] = (uintptr_t)live[i] / 4096;
    long minimum = n / 64 + 1;
    info("The remaining %s blocks would fit in %s pages of 4 KiB, but are spread over %s", num(n), num(minimum), num(distinct(where, n)));
    info("Replacing random blocks 1,000,000 times");
    for (int i = 0; i < 1000000; i++) {
        int k = below(n);
        checked_free(live[k]);
        live[k] = checked_malloc(64);
    }
    for (int i = 0; i < n; i++)
        where[i] = (uintptr_t)live[i] / 4096;
    long pages = distinct(where, n), limit = minimum * 2;
    if (pages > limit)
        fail("The blocks are now spread over %s pages, expected at most %s. Do new blocks go where memory is already well used?", num(pages), num(limit));
    success("✓ The blocks now use %s pages (limit: %s)", num(pages), num(limit));
}

static void drain(void) {
    enum { PEAK = 800000 };
    void **live = map_pages(PEAK * sizeof *live);
    uintptr_t *where = map_pages(PEAK * sizeof *where);
    info("Allocating 800,000 blocks of 64 bytes, then freeing most of them, more in some places than in others");
    int n = thin_out(live, PEAK, 500, 7);
    for (int i = 0; i < n; i++)
        where[i] = (uintptr_t)live[i] / HUGE;
    info("The remaining %s blocks (%.1f MiB) are spread over %zu huge pages", num(n), mib(n * 64l), distinct(where, n));
    static const size_t sizes[] = {80, 96, 112, 128};
    for (size_t s = 0; s < COUNT(sizes); s++) {
        info("Replacing random blocks 500,000 times, with new ones of %zu bytes", sizes[s]);
        for (int i = 0; i < 500000; i++) {
            int k = below(n);
            checked_free(live[k]);
            live[k] = checked_malloc(sizes[s]);
        }
    }
    for (int i = 0; i < n; i++)
        where[i] = (uintptr_t)live[i] / HUGE;
    size_t pages = distinct(where, n), limit = 11;
    if (pages > limit)
        fail("The %s blocks (%.1f MiB) are spread over %zu huge pages, expected at most %zu. Do new blocks go where memory is already well used?", num(n), mib(n * 128l), pages, limit);
    success("✓ The blocks (%.1f MiB) are now in %zu huge pages (limit: %zu)", mib(n * 128l), pages, limit);
}

static void *spike[600000];
static void spike_frees(void) {
    measure_begin();
    for (size_t i = 0; i < COUNT(spike); i++)
        free(spike[i]);
    measure_end();
}

static void trim(void) {
    enum { N = COUNT(spike) };
    memset(spike, 0, sizeof spike);
    long before = rss();
    info("Allocating 600,000 blocks of 200 to 400 bytes, and freeing them in random order");
    for (int i = 0; i < N; i++) {
        size_t size = between(200, 400);
        memset(spike[i] = checked_malloc(size), 1, size);
    }
    SHUFFLE(spike, N);
    long peak = rss();
    run_traced(spike_frees, SYSCALLS, 0);
    for (long i = 0; i < trace->syscalls && i < 64; i++) {
        long nr = trace->nr[i];
        if ((nr == SYS_munmap || nr == SYS_madvise) && (trace->args[i][0] % HUGE || trace->args[i][1] % HUGE))
            fail("free called %s(%#lx, %#lx). That breaks a huge page into small ones: give back whole, aligned huge pages only",
                 syscall_name(nr), trace->args[i][0], trace->args[i][1]);
    }
    for (int i = 0; i < N; i++)
        checked_free(spike[i]);
    long after = rss() - before;
    if (after > 32 * MIB)
        fail("Memory use went from %.0f MiB to %.0f MiB, expected at most 32 MiB when everything is free", mib(peak - before), mib(after));
    success("✓ Memory use went from %.0f MiB to %.0f MiB (limit: 32 MiB)", mib(peak - before), mib(after));
}

static void wave_calls(void) {
    static void *blocks[60000];
    for (int round = 0; round < 110; round++) {
        if (round == 10)
            measure_begin();
        for (size_t i = 0; i < COUNT(blocks); i++)
            *(char *)(blocks[i] = malloc(64)) = 1;
        for (size_t i = 0; i < COUNT(blocks); i++)
            free(blocks[i]);
    }
    measure_end();
}

static void waves(void) {
    info("Allocating 60,000 blocks of 64 bytes (3.7 MiB) and freeing them, 100 times");
    run_traced(wave_calls, SYSCALLS, 0);
    if (trace->syscalls > 50) {
        show_syscalls();
        fail("%s system calls, expected at most 50. Keep a little free memory, a program often needs it again soon", num(trace->syscalls));
    }
    success("✓ %ld system calls (limit: 50)", trace->syscalls);
}

// ===== Threads

static void *sleeper(void *arg) {
    (void)arg;
    free(malloc(100));
    for (;;)
        pause();
    return NULL;
}

static void fast_calls(void) {
    pthread_t t; // so that nobody can skip locking because there's only one thread
    start(&t, sleeper, NULL);
    static void *p[16];
    for (int round = 0; round < 3; round++) {
        if (round == 2)
            measure_begin();
        for (int k = 0; k < 10; k++) {
            for (int i = 0; i < 16; i++)
                p[i] = malloc(16 + i * 48);
            for (int i = 0; i < 16; i++)
                free(p[i]);
        }
    }
    measure_end();
}

static void fast_path(void) {
    info("Counting the instructions of 160 calls to malloc and 160 to free, for blocks of 16 to 736 bytes");
    long pairs = 160, limit = 200;
    run_traced(fast_calls, STEPS, 2000 * pairs);
    if (trace->atomic)
        fail("An atomic instruction ran, in %s. Most calls should only use memory that belongs to their thread", trace->atomic);
    success("✓ No atomic instructions, so no locks either");
    if (trace->steps > pairs * limit)
        fail("A malloc and a free take %s instructions on average, expected at most %ld", num(trace->steps / pairs), limit);
    success("✓ %ld instructions on average for a malloc and a free (limit: %ld)", trace->steps / pairs, limit);
}

static void *bench_work(void *arg) {
    seed = (uintptr_t)arg;
    void *live[256] = {0};
    for (int i = 0; i < 1000000; i++) {
        int k = below(256);
        free(live[k]);
        live[k] = malloc(16 + k * 3);
        *(char *)live[k] = 1;
    }
    for (int i = 0; i < 256; i++)
        free(live[i]);
    return NULL;
}

static void bench(void) { // timing only
    pthread_t t[4];
    double start_time = now();
    for (int i = 0; i < 4; i++)
        start(&t[i], bench_work, (void *)(uintptr_t)(rnd() | 1));
    for (int i = 0; i < 4; i++)
        pthread_join(t[i], NULL);
    printf("%.1f\n", (now() - start_time) * 1e3);
}

#define QUEUE 1024
static struct { struct block items[QUEUE]; unsigned head, tail; pthread_mutex_t lock; pthread_cond_t changed; } queue = {
    .lock = PTHREAD_MUTEX_INITIALIZER, .changed = PTHREAD_COND_INITIALIZER};
#define MESSAGES 1500000

static void *consume(void *arg) {
    (void)arg;
    struct block batch[64];
    for (int got = 0; got < MESSAGES;) {
        pthread_mutex_lock(&queue.lock);
        while (queue.tail == queue.head)
            pthread_cond_wait(&queue.changed, &queue.lock);
        int n = 0;
        while (n < 64 && queue.tail != queue.head)
            batch[n++] = queue.items[queue.tail++ % QUEUE];
        pthread_cond_signal(&queue.changed);
        pthread_mutex_unlock(&queue.lock);
        for (int i = 0; i < n; i++) {
            check(&batch[i]);
            checked_free(batch[i].p);
        }
        got += n;
    }
    return NULL;
}

static void producer_consumer(void) {
    info("One thread allocates 1,500,000 messages of 64 to 512 bytes, another one frees them");
    long before = rss();
    pthread_t t;
    start(&t, consume, NULL);
    struct block batch[64];
    long peak = 0;
    for (int sent = 0; sent < MESSAGES;) {
        int n = MESSAGES - sent < 64 ? MESSAGES - sent : 64;
        for (int i = 0; i < n; i++)
            batch[i] = new_block(between(64, 512));
        pthread_mutex_lock(&queue.lock);
        while (queue.head - queue.tail > QUEUE - 64)
            pthread_cond_wait(&queue.changed, &queue.lock);
        for (int i = 0; i < n; i++)
            queue.items[queue.head++ % QUEUE] = batch[i];
        pthread_cond_signal(&queue.changed);
        pthread_mutex_unlock(&queue.lock);
        sent += n;
        if (sent % 6400 == 0) {
            long r = rss() - before;
            peak = r > peak ? r : peak;
        }
    }
    pthread_join(t, NULL);
    if (peak > 24 * MIB)
        fail("At most 1,200 messages exist at a time, but memory use grew by %.0f MiB, expected at most 24 MiB. Can the producer use the blocks that the consumer freed?", mib(peak));
    success("✓ Memory use grew by %.1f MiB (limit: 24 MiB)", mib(peak));
}

static struct block left_behind[2000];
static void *short_life(void *arg) {
    int me = (uintptr_t)arg;
    seed = me * 7919 + 1;
    next_id = me * 1000 + 1;
    struct block blocks[100];
    for (int round = 0; round < 3; round++) {
        for (int i = 0; i < 100; i++)
            blocks[i] = new_block(between(1, 1500));
        for (int i = 0; i < 100; i++) {
            check(&blocks[i]);
            checked_free(blocks[i].p);
        }
    }
    left_behind[me] = new_block(100);
    return NULL;
}

static void short_lived(void) {
    info("Starting 2,000 threads, one after the other. Each uses 100 blocks at a time, and leaves one behind");
    for (int i = 0; i < 2000; i++)
        left_behind[i].id = 1;
    long before = rss();
    for (int i = 0; i < 2000; i++) {
        pthread_t t;
        start(&t, short_life, (void *)(uintptr_t)i);
        pthread_join(t, NULL);
        if (i >= 50) { // free it when its thread is long gone
            check(&left_behind[i - 50]);
            checked_free(left_behind[i - 50].p);
        }
    }
    success("✓ Blocks stay valid when their thread is gone, and other threads can free them");
    expect_growth(before, 16, "What happens to a thread's free blocks when it ends?");
}

// Threads that take turns, so that their calls to malloc alternate perfectly.
#define TEAM 4
#define SHARE 2000
static pthread_barrier_t turn;
static void *owned[TEAM][SHARE];
static size_t team_size;

static void *take_turns(void *arg) {
    int me = (uintptr_t)arg;
    for (int i = 0; i < SHARE; i++) {
        if (owned[me][i])
            free(owned[me][i]);
        pthread_barrier_wait(&turn);
        owned[me][i] = checked_malloc(team_size);
        if (i % 8 == 0)
            pthread_barrier_wait(&turn);
        else
            sched_yield();
        pthread_barrier_wait(&turn);
    }
    pthread_barrier_wait(&turn);
    return NULL;
}

static void run_team(const char *what) {
    pthread_t t[TEAM];
    for (int i = 0; i < TEAM; i++)
        start(&t[i], take_turns, (void *)(uintptr_t)i);
    for (int i = 0; i < TEAM; i++)
        pthread_join(t[i], NULL);
    // (line, thread) pairs: a line that appears with two threads is shared.
    static uintptr_t pairs[TEAM * SHARE * 2];
    size_t n = 0;
    for (int i = 0; i < TEAM; i++)
        for (int k = 0; k < SHARE; k++) {
            uintptr_t p = (uintptr_t)owned[i][k];
            pairs[n++] = p / 64 << 2 | i;
            pairs[n++] = (p + team_size - 1) / 64 << 2 | i;
        }
    size_t with_owner = distinct(pairs, n);
    for (size_t i = 0; i < n; i++)
        pairs[i] >>= 2;
    size_t lines = distinct(pairs, n);
    if (with_owner != lines)
        fail("%s of %s cache lines hold blocks of different threads (blocks of %zu bytes), expected none", num(with_owner - lines), num(lines), team_size);
    success("✓ %s, %zu bytes: no cache line is shared", what, team_size);
}

static void false_sharing(void) {
    pthread_barrier_init(&turn, NULL, TEAM);
    static const size_t sizes[] = {8, 24, 40};
    info("%d threads call malloc at the same time, again and again", TEAM);
    for (size_t s = 0; s < COUNT(sizes); s++) {
        team_size = sizes[s];
        memset(owned, 0, sizeof owned);
        run_team("New blocks");
    }
}

static void passive_sharing(void) {
    pthread_barrier_init(&turn, NULL, TEAM);
    static const size_t sizes[] = {8, 24, 40};
    info("The main thread allocates blocks and deals them out to %d threads. They free them and allocate their own", TEAM);
    for (size_t s = 0; s < COUNT(sizes); s++) {
        team_size = sizes[s];
        for (int k = 0; k < SHARE; k++)
            for (int i = 0; i < TEAM; i++)
                owned[i][k] = checked_malloc(team_size);
        run_team("Blocks after the exchange");
    }
}

// ===== Arenas

static void *(*arena_create_)(void);
static void *(*arena_malloc_)(void *, size_t);
static void (*arena_destroy_)(void *);
static void (*arena_reset_)(void *);

static void need_arenas(void) {
    arena_create_ = need("arena_create");
    arena_malloc_ = need("arena_malloc");
    arena_destroy_ = need("arena_destroy");
}

static void *new_arena(void) {
    DOING("-during arena_create()", 0, 0, 0);
    void *a = arena_create_();
    doing.call = NULL;
    if (!a)
        fail("arena_create() returned NULL");
    return a;
}

static struct block arena_block(void *arena, size_t size) {
    DOING("arena_malloc", 0, (uintptr_t)arena, size);
    void *p = arena_malloc_(arena, size);
    doing.call = NULL;
    check_pointer("arena_malloc", p, size, 16);
    struct block b = {p, size, next_id++ * 1000003};
    fill(&b);
    return b;
}

static void end_arena(void *a) {
    DOING("-during arena_destroy", 0, 0, 0);
    arena_destroy_(a);
    doing.call = NULL;
}

static size_t request_size(void) {
    size_t k = below(10);
    return k < 5 ? between(16, 64) : k < 8 ? between(65, 256) : between(257, 700);
}

static void *destroy_arena;
static void destroy_calls(void) {
    end_arena(new_arena()); // resolves symbols
    measure_begin();
    arena_destroy_(destroy_arena);
    measure_end();
}

static void arenas(void) {
    need_arenas();
    enum { REQUESTS = 64, BLOCKS = 80 };
    static struct block blocks[REQUESTS][BLOCKS];
    static void *arena[REQUESTS];
    info("Serving 64 requests at the same time, each with its own arena and 80 blocks of 16 to 700 bytes");
    for (int r = 0; r < REQUESTS; r++)
        arena[r] = new_arena();
    long bytes = 0, reads = 0;
    for (int i = 0; i < BLOCKS; i++)
        for (int r = 0; r < REQUESTS; r++) {
            blocks[r][i] = arena_block(arena[r], request_size());
            bytes += blocks[r][i].size;
        }
    for (int r = 0; r < REQUESTS; r++)
        for (int i = 0; i < BLOCKS; i++)
            check(&blocks[r][i]);
    success("✓ No block overlaps another");
    long misses = 0;
    for (int r = 0; r < REQUESTS; r++) {
        sim_reset(); // the memory of the other requests pushed everything out
        for (int i = 0; i < BLOCKS; i++, reads++)
            sim_touch(blocks[r][i].p);
        misses += sim.tlb_misses;
    }
    if (misses > REQUESTS * 8)
        fail("Reading the %ld blocks of a request takes %.1f TLB misses on average, expected at most 8 for %.0f KiB. Are they next to each other?",
             (long)BLOCKS, (double)misses / REQUESTS, bytes / 1024.0 / REQUESTS);
    success("✓ %.1f TLB misses to read the blocks of a request (limit: 8)", (double)misses / REQUESTS);
    for (int r = 0; r < REQUESTS; r++)
        end_arena(arena[r]);

    info("Creating and destroying 50,000 arenas, some with a block of 1 MiB");
    long before = rss();
    for (int i = 0; i < 50000; i++) {
        void *a = new_arena();
        for (int k = 0; k < 20; k++)
            arena_block(a, request_size());
        if (i % 500 == 0)
            arena_block(a, MIB);
        end_arena(a);
    }
    expect_growth(before, 16, "Does arena_destroy free all memory of the arena?");

    info("Counting the instructions of arena_destroy for an arena with 50,000 blocks");
    destroy_arena = new_arena();
    for (int i = 0; i < 50000; i++)
        arena_block(destroy_arena, 32);
    run_traced(destroy_calls, STEPS, 100000);
    if (trace->steps > 20000)
        fail("arena_destroy takes %s%s instructions, expected at most 20,000", trace->steps > 100000 ? "more than " : "", num(trace->steps));
    success("✓ %s instructions (limit: 20,000)", num(trace->steps));
}

static void serve(void *arena, int blocks, int touch) {
    for (int i = 0; i < blocks; i++) {
        size_t size = request_size();
        struct block b = arena_block(arena, size);
        if (touch)
            for (size_t at = 0; at < size; at += 64)
                sim_touch(b.p + at);
    }
    arena_reset_(arena);
}

static void reset_calls(void) {
    void *arena = new_arena();
    for (int i = 0; i < 20; i++)
        serve(arena, 1200, 0);
    measure_begin();
    for (int i = 0; i < 200; i++)
        serve(arena, 1000, 0);
    measure_end();
}

static void arena_resets(void) {
    need_arenas();
    arena_reset_ = need("arena_reset");
    void *arena = new_arena();
    info("Serving 1,000 requests with one arena: 80 blocks (about 14 KiB), then arena_reset");
    for (int i = 0; i < 20; i++)
        serve(arena, 80, 0);
    for (int i = 0; i < 1000; i++)
        serve(arena, 80, 1);
    if (sim.cache_misses > sim.accesses / 50)
        fail("%s cache misses in %s accesses, expected at most %s. Does every request get the same memory as the one before?", num(sim.cache_misses), num(sim.accesses), num(sim.accesses / 50));
    success("✓ %s cache misses in %s accesses (limit: %s)", num(sim.cache_misses), num(sim.accesses), num(sim.accesses / 50));

    info("Serving 200 requests of 1,000 blocks (about 180 KiB)");
    run_traced(reset_calls, SYSCALLS, 0);
    if (trace->syscalls > 10) {
        show_syscalls();
        fail("%s system calls, expected at most 10. Does arena_reset give back memory that the next request needs?", num(trace->syscalls));
    }
    success("✓ %ld system calls (limit: 10)", trace->syscalls);

    info("Serving one request of 64 MiB, then a small one");
    long before = rss();
    for (int i = 0; i < 64; i++)
        arena_block(arena, MIB);
    arena_reset_(arena);
    serve(arena, 80, 0);
    expect_growth(before, 8, "Does arena_reset keep too much?");
    end_arena(arena);
}

#include "replay.h"

#define SCENARIO(f) {#f, f}
static const struct { const char *name; void (*run)(void); } scenarios[] = {
    SCENARIO(fresh_blocks), SCENARIO(bump), SCENARIO(reuse), SCENARIO(split), SCENARIO(split_small),
    SCENARIO(merge_forward), SCENARIO(merge_backward), SCENARIO(merge_random), SCENARIO(zeroed), SCENARIO(zeroed_untouched),
    SCENARIO(resize), SCENARIO(alignment), SCENARIO(search), SCENARIO(large), SCENARIO(threads), SCENARIO(forks),
    SCENARIO(hot_and_cold), SCENARIO(dense), SCENARIO(scramble_all), SCENARIO(scramble_half), SCENARIO(coloring),
    SCENARIO(huge_pages), SCENARIO(chase), SCENARIO(pack), SCENARIO(drain), SCENARIO(trim), SCENARIO(waves),
    SCENARIO(fast_path), SCENARIO(bench), SCENARIO(producer_consumer), SCENARIO(short_lived), SCENARIO(false_sharing), SCENARIO(passive_sharing),
    SCENARIO(arenas), SCENARIO(arena_resets),
    SCENARIO(map_split), SCENARIO(map_merge), SCENARIO(map_kinds), SCENARIO(map_dense), SCENARIO(map_order), SCENARIO(map_fullest), SCENARIO(map_owners),
    SCENARIO(replay_list), SCENARIO(replay_dense), SCENARIO(replay_order), SCENARIO(replay_colors), SCENARIO(replay_huge), SCENARIO(replay_reset),
};

int main(int argc, char **argv) {
    if (argc != 3)
        return 2;
    seed = strtoull(argv[2], NULL, 10) * 2 + 1;
    for (int i = 0; i < 10; i++)
        rnd();
    catch_crashes();
    need("malloc");
    for (size_t i = 0; i < COUNT(scenarios); i++)
        if (!strcmp(argv[1], scenarios[i].name)) {
            scenarios[i].run();
            fflush(stdout);
            _exit(0);
        }
    return 2;
}
