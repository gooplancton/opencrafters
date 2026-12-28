#include "allocator.h"

#include <sys/mman.h>

// Empty regions to keep: a program that allocates and frees the same few
// megabytes in a loop shouldn't need the operating system every time.
#define MAX_EMPTY 4
#define ALL_FREE 0xfffffffeu // page 0 holds the region's own bookkeeping

// Regions by their number of free pages, so the fullest ones get used first.
static struct region *by_free[PAGES_PER_REGION];
static int empty_regions;

static void list_push(struct region *r) {
    struct region **head = &by_free[__builtin_popcount(r->free_pages)];
    r->prev = NULL;
    r->next = *head;
    if (r->next)
        r->next->prev = r;
    *head = r;
}

static void list_remove(struct region *r) {
    if (r->prev)
        r->prev->next = r->next;
    else
        by_free[__builtin_popcount(r->free_pages)] = r->next;
    if (r->next)
        r->next->prev = r->prev;
}

// Maps `size` bytes, aligned to 2 MiB.
static char *map_aligned(size_t size) {
    char *p = mmap(NULL, size + REGION_SIZE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    if (p == MAP_FAILED)
        return NULL;
    char *aligned = (char *)(((uintptr_t)p + REGION_SIZE - 1) & ~(REGION_SIZE - 1));
    size_t before = aligned - p, after = REGION_SIZE - before;
    if (before)
        munmap(p, before);
    if (after)
        munmap(aligned + size, after);
    return aligned;
}

// The start of `count` consecutive free pages, or 0.
static uint32_t find_run(uint32_t free, uint32_t count) {
    for (uint32_t i = 1; i < count && free; i++)
        free &= free >> 1;
    return free ? (uint32_t)__builtin_ctz(free) : 0;
}

struct slab *pages_alloc(uint32_t pages) {
    struct region *r = NULL;
    uint32_t first = 0;
    for (uint32_t n = pages; n < PAGES_PER_REGION && !first; n++)
        for (r = by_free[n]; r && !(first = find_run(r->free_pages, pages)); r = r->next)
            ;
    if (!first) {
        r = (struct region *)map_aligned(REGION_SIZE);
        if (!r)
            return NULL;
        madvise(r, REGION_SIZE, MADV_HUGEPAGE);
        r->free_pages = ALL_FREE;
        first = 1;
    } else {
        list_remove(r);
        empty_regions -= r->free_pages == ALL_FREE;
    }
    uint32_t mask = (uint32_t)(((uint64_t)1 << pages) - 1) << first;
    r->free_pages &= ~mask;
    list_push(r);

    struct slab *s = &r->slabs[first];
    s->first_page = first;
    s->pages = pages;
    s->base = (char *)r + first * PAGE;
    for (uint32_t i = first; i < first + pages; i++)
        r->slab_of_page[i] = s;
    return s;
}

void pages_free(struct slab *s) {
    struct region *r = region_of(s);
    list_remove(r);
    r->free_pages |= (uint32_t)(((uint64_t)1 << s->pages) - 1) << s->first_page;
    if (r->free_pages == ALL_FREE) {
        if (empty_regions == MAX_EMPTY) {
            munmap(r, REGION_SIZE);
            return;
        }
        empty_regions++;
    }
    list_push(r);
}

void *mapping_alloc(size_t size, size_t align) {
    // Blocks of the same size would all start at the same offset in a page,
    // and compete for the same cache sets. Start each one on another line.
    static uint32_t color;
    size_t offset = 2 * LINE + __atomic_fetch_add(&color, 1, __ATOMIC_RELAXED) % 62 * LINE;
    size_t lead = 0; // skipped before the header, so that it's at most 2 MiB before the block
    if (align > LINE) {
        offset = align;
        lead = align > REGION_SIZE ? align - REGION_SIZE : 0;
    }
    if (size > PTRDIFF_MAX - offset - 4 * REGION_SIZE)
        return NULL;
    size_t total = (offset + size + 4095) & ~(size_t)4095;
    char *base;
    if (align <= REGION_SIZE) {
        base = map_aligned(total);
    } else {
        char *p = map_aligned(total + align);
        if (!p)
            return NULL;
        base = (char *)(((uintptr_t)p + align - 1) & ~(align - 1));
        if (base != p)
            munmap(p, base - p);
        if (p + align != base)
            munmap(base + total, p + align - base);
    }
    if (!base)
        return NULL;
    if (lead) {
        munmap(base, lead);
        base += lead, offset -= lead, total -= lead;
    }
    if (size >= REGION_SIZE)
        madvise(base, total, MADV_HUGEPAGE);
    ((struct region *)base)->mapped = total;
    return base + offset;
}

void mapping_free(struct region *r) {
    munmap(r, r->mapped);
}
