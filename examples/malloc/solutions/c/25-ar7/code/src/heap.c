#include "allocator.h"

#include <string.h>
#include <sys/mman.h>

struct heap {
    struct slab *current[CLASSES];     // the slab that new blocks come from
    struct slab *bins[CLASSES][BINS];  // all others, by how full they are
    struct slab *pending;              // slabs with remote frees, under the global lock
    struct heap *next;                 // in the list of unused heaps
};

pthread_mutex_t global_lock = PTHREAD_MUTEX_INITIALIZER;

static __thread struct heap *my_heap;
static pthread_key_t exit_key;
static struct heap *unused_heaps;
// Slabs of finished threads that have both used and free slots.
static struct slab *abandoned[CLASSES];

// --- Size classes: 16, 32 ... 128, then four per power of two up to 32 KiB

static inline uint32_t class_of(size_t size) {
    if (size <= 128)
        return size ? (uint32_t)(size - 1) >> 4 : 0;
    uint32_t top = 63 - __builtin_clzll(size - 1);
    return 8 + (top - 7) * 4 + (uint32_t)((size - 1) >> (top - 2)) - 4;
}

static uint32_t stride_of(uint32_t class) {
    if (class < 8)
        return (class + 1) * 16;
    uint32_t size = (5 + (class - 8) % 4) << (5 + (class - 8) / 4);
    // With an even number of lines, blocks would only use some of the cache
    // sets. For 4096 bytes, just one.
    if (size >= 512 && size / LINE % 2 == 0)
        size += LINE;
    return size;
}

// --- Lists

static void link_slab(struct slab **head, struct slab *s) {
    s->prev = NULL;
    s->next = *head;
    if (s->next)
        s->next->prev = s;
    *head = s;
}

static void unlink_slab(struct slab **head, struct slab *s) {
    if (s->prev)
        s->prev->next = s->next;
    else
        *head = s->next;
    if (s->next)
        s->next->prev = s->prev;
}

static void bin_insert(struct heap *h, struct slab *s) {
    uint32_t bin = s->used * 8 / s->count;
    s->bin = bin;
    // The smallest `used` that still belongs in this bin, but free() must notice when it's 0.
    s->low = bin ? (bin * s->count + 7) / 8 : 1;
    link_slab(&h->bins[s->class][bin], s);
}

static void bin_remove(struct heap *h, struct slab *s) {
    unlink_slab(&h->bins[s->class][s->bin], s);
    s->bin = UNLINKED;
}

// --- Slabs

static struct slab *slab_new(uint32_t class) {
    static uint32_t color;
    uint32_t stride = stride_of(class);
    uint32_t pages = stride > 4096 + LINE ? 4 : 1;
    struct slab *s = pages_alloc(pages);
    if (!s)
        return NULL;
    uint32_t spare = pages * PAGE % stride;
    s->base += color++ * 37 % (spare / LINE + 1) * LINE; // 37: consecutive slabs start far apart
    s->class = class;
    s->stride = stride;
    s->count = pages * PAGE / stride;
    s->reciprocal = ((uint64_t)1 << 40) / stride + 1;
    s->used = 0;
    s->hint = 0;
    s->bin = UNLINKED;
    s->pending = false;
    uint32_t words = (s->count + 63) / 64;
    memset(s->free, 0xff, words * 8);
    if (s->count % 64)
        s->free[words - 1] = ((uint64_t)1 << s->count % 64) - 1;
    memset(s->remote, 0, words * 8);
    return s;
}

// Makes the slots that other threads freed available. Needs the global lock.
static void slab_collect(struct slab *s) {
    for (uint32_t w = 0; w < (s->count + 63) / 64; w++) {
        s->used -= __builtin_popcountll(s->remote[w]);
        s->free[w] |= s->remote[w];
        s->remote[w] = 0;
    }
    s->hint = 0;
    s->pending = false;
}

static void collect_pending(struct heap *h) {
    struct slab *s = h->pending;
    __atomic_store_n(&h->pending, NULL, __ATOMIC_RELAXED);
    while (s) {
        struct slab *next = s->next_pending;
        slab_collect(s);
        if (s != h->current[s->class]) {
            bin_remove(h, s);
            if (s->used)
                bin_insert(h, s);
            else
                pages_free(s);
        }
        s = next;
    }
}

// --- Threads

static void abandon(struct slab *s) {
    if (s->used == 0) {
        pages_free(s);
        return;
    }
    s->bin = UNLINKED;
    if (s->used < s->count) {
        s->bin = 0;
        link_slab(&abandoned[s->class], s);
    }
    __atomic_store_n(&s->owner, NULL, __ATOMIC_RELAXED);
}

static void thread_exit(void *arg) {
    struct heap *h = arg;
    my_heap = NULL;
    pthread_mutex_lock(&global_lock);
    collect_pending(h);
    for (uint32_t c = 0; c < CLASSES; c++) {
        if (h->current[c])
            abandon(h->current[c]);
        h->current[c] = NULL;
        for (uint32_t b = 0; b < BINS; b++) {
            for (struct slab *s = h->bins[c][b], *next; s; s = next) {
                next = s->next;
                abandon(s);
            }
            h->bins[c][b] = NULL;
        }
    }
    h->next = unused_heaps;
    unused_heaps = h;
    pthread_mutex_unlock(&global_lock);
}

static struct heap *heap_new(void) {
    pthread_mutex_lock(&global_lock);
    if (!unused_heaps) {
        size_t size = 16 * sizeof(struct heap);
        struct heap *heaps = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (heaps == MAP_FAILED) {
            pthread_mutex_unlock(&global_lock);
            return NULL;
        }
        for (int i = 0; i < 16; i++) {
            heaps[i].next = unused_heaps;
            unused_heaps = &heaps[i];
        }
    }
    struct heap *h = unused_heaps;
    unused_heaps = h->next;
    pthread_mutex_unlock(&global_lock);
    my_heap = h; // before pthread_setspecific, which may call calloc
    pthread_setspecific(exit_key, h);
    return h;
}

// fork() only copies the calling thread. If another one holds the lock at that
// moment, nobody would ever unlock it in the child.
static void before_fork(void) { pthread_mutex_lock(&global_lock); }
static void after_fork(void) { pthread_mutex_unlock(&global_lock); }

__attribute__((constructor)) static void heap_init(void) {
    pthread_key_create(&exit_key, thread_exit);
    if (my_heap) // something allocated before this ran
        pthread_setspecific(exit_key, my_heap);
    pthread_atfork(before_fork, after_fork, after_fork);
}

// --- malloc

static inline void *slab_take(struct slab *s) {
    for (uint32_t w = s->hint; w < (s->count + 63) / 64; w++) {
        uint64_t bits = s->free[w];
        if (LIKELY(bits)) {
            s->hint = w;
            s->free[w] = bits & (bits - 1);
            s->used++;
            return s->base + (size_t)(w * 64 + __builtin_ctzll(bits)) * s->stride;
        }
    }
    return NULL;
}

static __attribute__((noinline)) void *malloc_slow(struct heap *h, uint32_t class) {
    if (!h && !(h = heap_new()))
        return NULL;
    if (__atomic_load_n(&h->pending, __ATOMIC_RELAXED)) {
        pthread_mutex_lock(&global_lock);
        collect_pending(h);
        pthread_mutex_unlock(&global_lock);
    }
    struct slab *s = h->current[class];
    if (s) {
        if (s->used < s->count)
            return slab_take(s);
        h->current[class] = NULL;
        bin_insert(h, s);
    }
    // The fullest slab that has room: the emptier ones may then empty completely.
    s = NULL;
    for (int b = BIN_FULL - 1; b >= 0 && !s; b--)
        s = h->bins[class][b];
    if (s) {
        bin_remove(h, s);
    } else {
        pthread_mutex_lock(&global_lock);
        s = abandoned[class];
        if (s) {
            unlink_slab(&abandoned[class], s);
            s->bin = UNLINKED;
            s->hint = 0;
        } else {
            s = slab_new(class);
        }
        if (s)
            __atomic_store_n(&s->owner, h, __ATOMIC_RELAXED);
        pthread_mutex_unlock(&global_lock);
        if (!s)
            return NULL;
    }
    s->low = 0; // the current slab stays, even if it's empty
    h->current[class] = s;
    return slab_take(s);
}

void *heap_malloc(size_t size) {
    struct heap *h = my_heap;
    uint32_t class = class_of(size);
    if (LIKELY(h)) {
        struct slab *s = h->current[class];
        if (LIKELY(s)) {
            void *p = slab_take(s);
            if (LIKELY(p))
                return p;
        }
    }
    return malloc_slow(h, class);
}

// --- free

static __attribute__((noinline)) void free_remote(struct slab *s, uint32_t slot) {
    pthread_mutex_lock(&global_lock);
    struct heap *owner = s->owner;
    if (owner) {
        s->remote[slot / 64] |= (uint64_t)1 << slot % 64;
        if (!s->pending) {
            s->pending = true;
            s->next_pending = owner->pending;
            __atomic_store_n(&owner->pending, s, __ATOMIC_RELAXED);
        }
    } else {
        s->free[slot / 64] |= (uint64_t)1 << slot % 64;
        s->used--;
        if (s->bin == UNLINKED) {
            s->bin = 0;
            link_slab(&abandoned[s->class], s);
        }
        if (s->used == 0) {
            unlink_slab(&abandoned[s->class], s);
            pages_free(s);
        }
    }
    pthread_mutex_unlock(&global_lock);
}

static __attribute__((noinline)) void free_low(struct heap *h, struct slab *s) {
    bin_remove(h, s);
    if (s->used) {
        bin_insert(h, s);
        return;
    }
    pthread_mutex_lock(&global_lock);
    pages_free(s);
    pthread_mutex_unlock(&global_lock);
}

void slab_free(struct slab *s, void *p) {
    struct heap *h = my_heap;
    uint32_t slot = slot_of(s, p);
    if (UNLIKELY(!h || __atomic_load_n(&s->owner, __ATOMIC_RELAXED) != h)) {
        free_remote(s, slot);
        return;
    }
    uint32_t w = slot / 64;
    s->free[w] |= (uint64_t)1 << slot % 64;
    if (w < s->hint)
        s->hint = w;
    if (UNLIKELY(--s->used < s->low))
        free_low(h, s);
}
