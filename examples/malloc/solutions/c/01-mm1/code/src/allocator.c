#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <sys/mman.h>

#include "debug.h"

// Everything is compiled with hidden visibility: only functions marked EXPORT
// can be seen, and replaced, from outside this library.
#define EXPORT __attribute__((visibility("default")))

// Runs once, when the library is loaded.
__attribute__((constructor)) static void allocator_loaded(void) {
}

EXPORT void *malloc(size_t size) {
    // Ask the operating system for new pages, just for this block.
    void *block = mmap(NULL, size ? size : 1, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (block != MAP_FAILED)
        return block;
    errno = ENOMEM;
    return NULL;
}

EXPORT void free(void *ptr) {
    (void)ptr; // Blocks are never reused, for now.
}
