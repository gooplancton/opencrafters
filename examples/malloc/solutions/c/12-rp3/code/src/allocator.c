// A general-purpose allocator: blocks with headers, free neighbors get merged,
// and free blocks are kept in lists by size. One lock protects everything.
#include <errno.h>
#include <pthread.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>

#define EXPORT __attribute__((visibility("default")))

// Every block starts with a header, and the program gets the memory after it.
// Blocks lie next to each other in a chunk, so `size` leads to the next one
// and `prev_size` to the one before.
struct header {
    size_t prev_size; // 0 for the first block of a chunk
    size_t size;      // header included, a multiple of 16. The lowest bits hold flags.
};
#define USED 1   // not in a free list
#define MAPPED 2 // has its own mapping, `prev_size` bytes after the start of it

// Free blocks use the memory after their header for list pointers.
struct free_block {
    struct header h;
    struct free_block *next, *prev;
};

#define HEADER sizeof(struct header)
#define MIN_BLOCK sizeof(struct free_block)
#define CHUNK ((size_t)4 << 20)
#define MAPPED_FROM ((size_t)512 << 10)
#define OS_PAGE ((size_t)4096)

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;

// Free lists: four per power of two. A bit in `not_empty` for each list.
#define BINS 64
static struct free_block *bins[BINS];
static uint64_t not_empty;

static size_t size_of(const struct header *h) { return h->size & ~(size_t)15; }
static struct header *next_block(struct header *h) { return (struct header *)((char *)h + size_of(h)); }
static struct header *prev_block(struct header *h) { return (struct header *)((char *)h - h->prev_size); }
static struct header *header_of(void *p) { return (struct header *)((char *)p - HEADER); }

// The last bin whose smallest size isn't larger than `size` (at least 32).
static int bin_of(size_t size) {
    int top = 63 - __builtin_clzll(size);
    int bin = (top - 5) * 4 + (int)(size >> (top - 2) & 3);
    return bin < BINS ? bin : BINS - 1;
}

static void insert(struct header *h) {
    struct free_block *b = (struct free_block *)h;
    int bin = bin_of(size_of(h));
    b->prev = NULL;
    b->next = bins[bin];
    if (b->next)
        b->next->prev = b;
    bins[bin] = b;
    not_empty |= 1ull << bin;
}

static void take_out(struct header *h) {
    struct free_block *b = (struct free_block *)h;
    int bin = bin_of(size_of(h));
    if (b->prev)
        b->prev->next = b->next;
    else if (!(bins[bin] = b->next))
        not_empty &= ~(1ull << bin);
    if (b->next)
        b->next->prev = b->prev;
}

// Sets the size of a block, and tells the next one.
static void set_size(struct header *h, size_t size, size_t flags) {
    h->size = size | flags;
    next_block(h)->prev_size = size;
}

// Turns a block into a free one, together with free neighbors.
static void make_free(struct header *h) {
    size_t size = size_of(h);
    struct header *next = next_block(h);
    if (!(next->size & USED)) {
        take_out(next);
        size += size_of(next);
    }
    if (h->prev_size && !(prev_block(h)->size & USED)) {
        h = prev_block(h);
        take_out(h);
        size += size_of(h);
    }
    set_size(h, size, 0);
    insert(h);
}

// Shortens a used block, if what's left over is large enough for a block.
static void trim(struct header *h, size_t size) {
    size_t left = size_of(h) - size;
    if (left < MIN_BLOCK)
        return;
    set_size(h, size, USED);
    struct header *rest = next_block(h);
    set_size(rest, left, USED);
    make_free(rest);
}

static bool add_chunk(void) {
    char *p = mmap(NULL, CHUNK, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED)
        return false;
    // A header without a block marks the end. It counts as used, so nothing merges with it.
    struct header *first = (struct header *)p, *end = (struct header *)(p + CHUNK - HEADER);
    end->size = USED;
    first->prev_size = 0;
    set_size(first, CHUNK - HEADER, 0);
    insert(first);
    return true;
}

static struct header *find(size_t size) {
    int bin = bin_of(size);
    // Blocks in this bin may be too small. Look at a few of them only.
    int tries = 8;
    for (struct free_block *b = bins[bin]; b && tries--; b = b->next)
        if (size_of(&b->h) >= size)
            return &b->h;
    // Any block in a higher bin is large enough.
    uint64_t higher = bin + 1 < BINS ? not_empty >> (bin + 1) << (bin + 1) : 0;
    return higher ? &bins[__builtin_ctzll(higher)]->h : NULL;
}

static size_t block_size(size_t size) {
    size_t total = (size + HEADER + 15) & ~(size_t)15;
    return total < MIN_BLOCK ? MIN_BLOCK : total;
}

static void *map_block(size_t align, size_t size) {
    size_t total = (size + HEADER + align + OS_PAGE - 1) & ~(OS_PAGE - 1);
    char *p = mmap(NULL, total, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED)
        return NULL;
    char *block = (char *)(((uintptr_t)p + HEADER + align - 1) & ~(align - 1));
    struct header *h = header_of(block);
    h->prev_size = (char *)h - p;
    h->size = (total - h->prev_size) | USED | MAPPED;
    return block;
}

static void *allocate(size_t align, size_t size) {
    if (size > PTRDIFF_MAX - 2 * align - 2 * OS_PAGE) {
        errno = ENOMEM;
        return NULL;
    }
    // For larger alignments, leave room for a free block before the aligned address.
    size_t extra = align > 16 ? align + MIN_BLOCK : 0;
    size_t total = block_size(size);
    if (total + extra >= MAPPED_FROM) {
        void *p = map_block(align, size);
        if (!p)
            errno = ENOMEM;
        return p;
    }
    pthread_mutex_lock(&lock);
    struct header *h = find(total + extra);
    if (!h && add_chunk())
        h = find(total + extra);
    if (!h) {
        pthread_mutex_unlock(&lock);
        errno = ENOMEM;
        return NULL;
    }
    take_out(h);
    h->size |= USED;
    if (extra && (uintptr_t)(h + 1) % align) {
        char *block = (char *)(((uintptr_t)(h + 1) + MIN_BLOCK + align - 1) & ~(align - 1));
        size_t before = (char *)header_of(block) - (char *)h, after = size_of(h) - before;
        set_size(h, before, USED);
        struct header *aligned = next_block(h);
        set_size(aligned, after, USED);
        make_free(h);
        h = aligned;
    }
    trim(h, total);
    pthread_mutex_unlock(&lock);
    return h + 1;
}

static size_t usable_size(void *p) { return size_of(header_of(p)) - HEADER; }

static void release(void *p) {
    if (!p)
        return;
    struct header *h = header_of(p);
    if (h->size & MAPPED) {
        int saved = errno;
        munmap((char *)h - h->prev_size, h->prev_size + size_of(h));
        errno = saved;
        return;
    }
    pthread_mutex_lock(&lock);
    make_free(h);
    pthread_mutex_unlock(&lock);
}

// Tries to resize without moving.
static bool resize_in_place(struct header *h, size_t size) {
    if (h->size & MAPPED)
        return size + HEADER <= size_of(h) && size >= size_of(h) / 2;
    if (size >= MAPPED_FROM)
        return false;
    size_t total = block_size(size);
    pthread_mutex_lock(&lock);
    struct header *next = next_block(h);
    if (total > size_of(h) && !(next->size & USED) && size_of(h) + size_of(next) >= total) {
        take_out(next);
        set_size(h, size_of(h) + size_of(next), USED);
    }
    bool fits = total <= size_of(h);
    if (fits)
        trim(h, total);
    pthread_mutex_unlock(&lock);
    return fits;
}

static bool is_power_of_two(size_t n) { return n && !(n & (n - 1)); }

EXPORT void *malloc(size_t size) { return allocate(16, size); }

EXPORT void free(void *p) { release(p); }

EXPORT void *calloc(size_t count, size_t size) {
    size_t total;
    if (__builtin_mul_overflow(count, size, &total)) {
        errno = ENOMEM;
        return NULL;
    }
    void *p = allocate(16, total);
    if (p && !(header_of(p)->size & MAPPED)) // a new mapping is already zero
        memset(p, 0, total);
    return p;
}

EXPORT void *realloc(void *p, size_t size) {
    if (!p)
        return allocate(16, size);
    if (resize_in_place(header_of(p), size))
        return p;
    void *q = allocate(16, size);
    if (!q)
        return NULL;
    size_t old = usable_size(p);
    memcpy(q, p, old < size ? old : size);
    release(p);
    return q;
}

EXPORT void *aligned_alloc(size_t align, size_t size) {
    if (!is_power_of_two(align)) {
        errno = EINVAL;
        return NULL;
    }
    return allocate(align < 16 ? 16 : align, size);
}

EXPORT void *memalign(size_t align, size_t size) { return aligned_alloc(align, size); }

EXPORT void *valloc(size_t size) { return allocate(OS_PAGE, size); }

EXPORT void *pvalloc(size_t size) {
    if (size > PTRDIFF_MAX) {
        errno = ENOMEM;
        return NULL;
    }
    return allocate(OS_PAGE, (size + OS_PAGE - 1) & ~(OS_PAGE - 1));
}

EXPORT int posix_memalign(void **out, size_t align, size_t size) {
    if (!is_power_of_two(align) || align % sizeof(void *))
        return EINVAL;
    int saved = errno;
    void *p = allocate(align < 16 ? 16 : align, size);
    errno = saved;
    if (!p)
        return ENOMEM;
    *out = p;
    return 0;
}

EXPORT size_t malloc_usable_size(void *p) { return p ? usable_size(p) : 0; }

// fork() only copies the calling thread. If another one holds the lock at that
// moment, nobody would ever unlock it in the child.
static void before_fork(void) { pthread_mutex_lock(&lock); }
static void after_fork(void) { pthread_mutex_unlock(&lock); }

__attribute__((constructor)) static void allocator_loaded(void) {
    pthread_atfork(before_fork, after_fork, after_fork);
}
