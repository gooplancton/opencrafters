#include "profiler.h"

#include <stdlib.h>
#include <string.h>

// Doubles the size when `count` reaches a power of two.
void *grow(void *array, size_t count, size_t size) {
    if (count & (count - 1) || (count && count < 16))
        return array;
    array = realloc(array, (count ? count * 2 : 16) * size);
    if (!array) {
        fprintf(stderr, "out of memory\n");
        exit(1);
    }
    return array;
}

uint64_t read_uint(struct reader *r, int bytes) {
    if (r->end - r->at < bytes) {
        r->at = r->end;
        return 0;
    }
    uint64_t value = 0;
    memcpy(&value, r->at, bytes); // both x86-64 and arm64 are little-endian
    r->at += bytes;
    return value;
}

uint64_t read_uleb(struct reader *r) {
    uint64_t value = 0;
    for (int shift = 0;; shift += 7) {
        uint8_t byte = read_uint(r, 1);
        if (shift < 64)
            value |= (uint64_t)(byte & 0x7f) << shift;
        if (!(byte & 0x80))
            return value;
    }
}

int64_t read_sleb(struct reader *r) {
    uint64_t value = 0;
    for (int shift = 0;;) {
        uint8_t byte = read_uint(r, 1);
        if (shift < 64)
            value |= (uint64_t)(byte & 0x7f) << shift;
        shift += 7;
        if (!(byte & 0x80)) {
            if (byte & 0x40 && shift < 64)
                value |= ~(uint64_t)0 << shift; // negative
            return value;
        }
    }
}

const char *read_string(struct reader *r) {
    const char *s = (const char *)r->at;
    const uint8_t *zero = memchr(r->at, 0, r->end - r->at);
    if (!zero)
        return r->at = r->end, "";
    r->at = zero + 1;
    return s;
}

void skip(struct reader *r, uint64_t bytes) {
    r->at = bytes < (uint64_t)(r->end - r->at) ? r->at + bytes : r->end;
}

static uint64_t hash(const char *s) {
    uint64_t h = 14695981039346656037u; // FNV-1a
    for (; *s; s++)
        h = (h ^ (uint8_t)*s) * 1099511628211u;
    return h ^ h >> 32;
}

struct count *count_of(struct counts *c, const char *name) {
    if (c->used * 2 >= c->slots) {
        c->slots = c->slots ? c->slots * 2 : 64;
        free(c->index);
        c->index = calloc(c->slots, sizeof *c->index);
        for (size_t i = 0; i < c->used; i++) {
            size_t slot = hash(c->items[i].name) % c->slots;
            while (c->index[slot])
                slot = (slot + 1) % c->slots;
            c->index[slot] = i + 1;
        }
    }
    size_t slot = hash(name) % c->slots;
    for (; c->index[slot]; slot = (slot + 1) % c->slots)
        if (!strcmp(c->items[c->index[slot] - 1].name, name))
            return &c->items[c->index[slot] - 1];
    c->items = grow(c->items, c->used, sizeof *c->items);
    c->items[c->used] = (struct count){.name = strdup(name)};
    c->index[slot] = c->used + 1;
    return &c->items[c->used++];
}

long total_of(const struct counts *c) {
    long total = 0;
    for (size_t i = 0; i < c->used; i++)
        total += c->items[i].count;
    return total;
}
