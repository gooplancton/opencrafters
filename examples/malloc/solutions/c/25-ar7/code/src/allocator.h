// How the pieces fit together:
//
//   regions.c    gets 2 MiB regions from the operating system, and hands out runs
//                of 64 KiB pages from them. Very large blocks get their own mapping.
//   heap.c       cuts runs of pages into slabs of equal slots. Every thread has a
//                heap that owns slabs, so most calls need no lock.
//   allocator.c  the exported functions of the malloc family.
//   arena.c      arenas, on top of malloc.
//
// Nothing is stored next to the blocks. A region is aligned to its size, so
// free() finds the region of a pointer, and in it the slab, with a bit mask.
#ifndef ALLOCATOR_H
#define ALLOCATOR_H

#include <pthread.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define EXPORT __attribute__((visibility("default")))
#define LIKELY(x) __builtin_expect(!!(x), 1)
#define UNLIKELY(x) __builtin_expect(!!(x), 0)

#define LINE 64
#define REGION_SIZE ((size_t)2 << 20)
#define PAGE_SHIFT 16
#define PAGE ((size_t)1 << PAGE_SHIFT)
#define PAGES_PER_REGION 32

#define CLASSES 40
#define CLASS_RUN 255 // a "slab" that is a single block of whole pages
#define MAX_SMALL ((size_t)32 << 10)
#define MAX_RUN ((size_t)512 << 10)
#define BITMAP_WORDS 64

// Slabs are grouped by how full they are: 0 to 7 eighths, and completely full.
#define BINS 9
#define BIN_FULL 8
#define UNLINKED 255

struct heap;

struct slab {
    // Read by every thread that frees a block, rarely written.
    struct heap *owner; // NULL if the thread that owned it is gone
    char *base;
    uint64_t reciprocal; // 2^40 / stride, rounded up: a division is a multiplication
    uint32_t stride;
    uint32_t count;
    uint8_t class;
    uint8_t first_page;
    uint8_t pages;

    // Only touched by the owner.
    _Alignas(LINE) uint64_t free[BITMAP_WORDS];
    uint32_t used;
    uint32_t low;  // free() has more to do when `used` drops below this
    uint32_t hint; // no free slots in the words before this one
    uint8_t bin;
    struct slab *next, *prev;

    // Blocks freed by other threads. Protected by the global lock.
    _Alignas(LINE) uint64_t remote[BITMAP_WORDS];
    struct slab *next_pending;
    bool pending;
};

struct region {
    // Both kinds of region start with this.
    size_t mapped; // for a block with its own mapping: the size of the mapping. Otherwise 0.
    uint32_t free_pages;
    struct region *next, *prev;
    // Only in regions that are divided into pages.
    struct slab *slab_of_page[PAGES_PER_REGION];
    struct slab slabs[PAGES_PER_REGION];
};

// Protects the regions, abandoned slabs, and the remote frees of all slabs.
extern pthread_mutex_t global_lock;

// Any pointer into a slab, or to a block in its own mapping. The -1 is for
// blocks aligned to 2 MiB or more: they start where the next region would.
static inline struct region *region_of(const void *p) {
    return (struct region *)(((uintptr_t)p - 1) & ~(REGION_SIZE - 1));
}

static inline struct slab *slab_of(struct region *r, const void *p) {
    return r->slab_of_page[((uintptr_t)p - (uintptr_t)r) >> PAGE_SHIFT];
}

static inline uint32_t slot_of(const struct slab *s, const void *p) {
    return (uint32_t)(((uint64_t)((const char *)p - s->base) * s->reciprocal) >> 40);
}

// regions.c. The first two need the global lock.
struct slab *pages_alloc(uint32_t pages);
void pages_free(struct slab *s);
void *mapping_alloc(size_t size, size_t align);
void mapping_free(struct region *r);

// heap.c
void *heap_malloc(size_t size); // for size <= MAX_SMALL
void slab_free(struct slab *s, void *p);

// allocator.c
void *allocate(size_t size);
void release(void *p);

#endif
