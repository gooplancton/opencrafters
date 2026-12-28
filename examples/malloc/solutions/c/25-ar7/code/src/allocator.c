#include "allocator.h"

#include <errno.h>
#include <string.h>

// A block of whole pages, for sizes that would waste too much in a slab.
static void *run_alloc(size_t size) {
    static uint32_t color;
    pthread_mutex_lock(&global_lock);
    uint32_t pages = (uint32_t)((size + 4096 + PAGE - 1) >> PAGE_SHIFT);
    struct slab *s = pages_alloc(pages);
    if (s) {
        s->owner = NULL;
        s->class = CLASS_RUN;
        s->base += color++ % 64 * LINE; // see mapping_alloc
    }
    pthread_mutex_unlock(&global_lock);
    return s ? s->base : NULL;
}

void *allocate(size_t size) {
    void *p;
    if (LIKELY(size <= MAX_SMALL))
        p = heap_malloc(size);
    else if (size <= MAX_RUN)
        p = run_alloc(size);
    else
        p = mapping_alloc(size, 1);
    if (UNLIKELY(!p))
        errno = ENOMEM;
    return p;
}

void release(void *p) {
    if (UNLIKELY(!p))
        return;
    struct region *r = region_of(p);
    if (UNLIKELY(r->mapped)) {
        int saved = errno;
        mapping_free(r);
        errno = saved;
        return;
    }
    struct slab *s = slab_of(r, p);
    if (LIKELY(s->class != CLASS_RUN)) {
        slab_free(s, p);
        return;
    }
    pthread_mutex_lock(&global_lock);
    pages_free(s);
    pthread_mutex_unlock(&global_lock);
}

static size_t usable_size(void *p) {
    struct region *r = region_of(p);
    if (r->mapped)
        return (char *)r + r->mapped - (char *)p;
    struct slab *s = slab_of(r, p);
    if (s->class == CLASS_RUN)
        return (char *)r + (s->first_page + s->pages) * PAGE - (char *)p;
    return s->base + (size_t)(slot_of(s, p) + 1) * s->stride - (char *)p;
}

static void *allocate_aligned(size_t align, size_t size) {
    if (align <= 16)
        return allocate(size);
    if (align <= 4096 && size <= MAX_RUN - 4096) {
        // free() accepts any pointer into a slot, so we can move forward to an aligned address.
        char *p = allocate(size + align - 16);
        return p ? (void *)(((uintptr_t)p + align - 1) & ~(align - 1)) : NULL;
    }
    void *p = mapping_alloc(size, align);
    if (!p)
        errno = ENOMEM;
    return p;
}

static bool is_power_of_two(size_t n) { return n && !(n & (n - 1)); }

EXPORT void *malloc(size_t size) { return allocate(size); }

EXPORT void free(void *p) { release(p); }

EXPORT void *calloc(size_t count, size_t size) {
    size_t total;
    if (__builtin_mul_overflow(count, size, &total)) {
        errno = ENOMEM;
        return NULL;
    }
    void *p = allocate(total);
    // A block with its own mapping is fresh from the operating system: already zero.
    if (p && total <= MAX_RUN)
        memset(p, 0, total);
    return p;
}

EXPORT void *realloc(void *p, size_t size) {
    if (!p)
        return allocate(size);
    size_t old = usable_size(p);
    if (size <= old && (size >= old / 4 || old <= 64))
        return p;
    void *q = allocate(size);
    if (!q)
        return NULL;
    memcpy(q, p, old < size ? old : size);
    release(p);
    return q;
}

EXPORT void *aligned_alloc(size_t align, size_t size) {
    if (!is_power_of_two(align)) {
        errno = EINVAL;
        return NULL;
    }
    return allocate_aligned(align, size);
}

EXPORT void *memalign(size_t align, size_t size) { return aligned_alloc(align, size); }

EXPORT void *valloc(size_t size) { return allocate_aligned(4096, size); }

EXPORT void *pvalloc(size_t size) { return allocate_aligned(4096, (size + 4095) & ~(size_t)4095); }

EXPORT int posix_memalign(void **out, size_t align, size_t size) {
    if (!is_power_of_two(align) || align % sizeof(void *))
        return EINVAL;
    int saved = errno;
    void *p = allocate_aligned(align, size);
    errno = saved;
    if (!p)
        return ENOMEM;
    *out = p;
    return 0;
}

EXPORT size_t malloc_usable_size(void *p) { return p ? usable_size(p) : 0; }
