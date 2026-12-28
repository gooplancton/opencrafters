#include "allocator.h"

#include <errno.h>

#define FIRST_CHUNK ((size_t)16 << 10)
#define MAX_CHUNK ((size_t)1 << 20)

struct chunk {
    struct chunk *next;
    size_t size; // header included
};

struct arena {
    char *cursor, *end;
    struct chunk *chunks; // newest first
    size_t next_size;
};

static void start_chunk(struct arena *a, struct chunk *c) {
    a->cursor = (char *)(((uintptr_t)(c + 1) + 15) & ~(uintptr_t)15);
    a->end = (char *)c + c->size;
}

EXPORT struct arena *arena_create(void) {
    struct arena *a = allocate(sizeof *a);
    if (a)
        *a = (struct arena){.next_size = FIRST_CHUNK};
    return a;
}

EXPORT void *arena_malloc(struct arena *a, size_t size) {
    if (size > PTRDIFF_MAX) {
        errno = ENOMEM;
        return NULL;
    }
    size = (size + 15) & ~(size_t)15;
    if (UNLIKELY(size > (size_t)(a->end - a->cursor))) {
        size_t needed = size + sizeof(struct chunk) + 16;
        size_t chunk_size = a->next_size > needed ? a->next_size : needed;
        struct chunk *c = allocate(chunk_size);
        if (!c)
            return NULL;
        c->size = chunk_size;
        c->next = a->chunks;
        a->chunks = c;
        if (a->next_size < MAX_CHUNK)
            a->next_size *= 2;
        start_chunk(a, c);
    }
    void *p = a->cursor;
    a->cursor += size;
    return p;
}

// Keeps the largest chunk of up to 1 MiB, so that after a few requests of
// similar size, one chunk is enough and it's never given back.
EXPORT void arena_reset(struct arena *a) {
    struct chunk *keep = NULL;
    for (struct chunk *c = a->chunks, *next; c; c = next) {
        next = c->next;
        struct chunk *unwanted = c;
        if (c->size <= MAX_CHUNK && (!keep || c->size > keep->size)) {
            unwanted = keep;
            keep = c;
        }
        release(unwanted);
    }
    a->chunks = keep;
    a->cursor = a->end = NULL;
    a->next_size = FIRST_CHUNK;
    if (keep) {
        keep->next = NULL;
        a->next_size = keep->size < MAX_CHUNK ? keep->size * 2 : MAX_CHUNK;
        start_chunk(a, keep);
    }
}

EXPORT void arena_destroy(struct arena *a) {
    if (!a)
        return;
    for (struct chunk *c = a->chunks, *next; c; c = next) {
        next = c->next;
        release(c);
    }
    release(a);
}
