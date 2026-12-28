#include "profiler.h"

#include <elf.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

static bool inside(const struct elf *e, uint64_t offset, uint64_t size) {
    return offset <= e->size && size <= e->size - offset;
}

static bool section_at(const struct elf *e, size_t index, struct section *out, uint32_t *name) {
    const Elf64_Ehdr *h = (const Elf64_Ehdr *)e->data;
    if (index >= h->e_shnum || !inside(e, h->e_shoff, h->e_shnum * sizeof(Elf64_Shdr)))
        return false;
    const Elf64_Shdr *s = (const Elf64_Shdr *)(e->data + h->e_shoff) + index;
    if (s->sh_type == SHT_NOBITS || !inside(e, s->sh_offset, s->sh_size))
        return false;
    *out = (struct section){s->sh_addr, e->data + s->sh_offset, s->sh_size, s->sh_link};
    *name = s->sh_name;
    return true;
}

static const char *string_at(const struct section *strings, uint32_t offset) {
    if (offset >= strings->size)
        return "";
    struct reader r = {strings->data + offset, strings->data + strings->size};
    return read_string(&r);
}

bool elf_section(const struct elf *e, const char *name, struct section *out) {
    const Elf64_Ehdr *h = (const Elf64_Ehdr *)e->data;
    struct section names;
    uint32_t at;
    if (!section_at(e, h->e_shstrndx, &names, &at))
        return false;
    for (size_t i = 0; i < h->e_shnum; i++)
        if (section_at(e, i, out, &at) && !strcmp(string_at(&names, at), name))
            return true;
    return false;
}

static int by_address(const void *a, const void *b) {
    const struct function *x = a, *y = b;
    if (x->address != y->address)
        return x->address < y->address ? -1 : 1;
    return strcmp(x->name, y->name);
}

static void load_functions(struct elf *e) {
    struct section table, strings;
    uint32_t unused;
    if ((!elf_section(e, ".symtab", &table) && !elf_section(e, ".dynsym", &table)) || !section_at(e, table.link, &strings, &unused))
        return;
    const Elf64_Sym *symbols = (const Elf64_Sym *)table.data;
    for (size_t i = 0; i < table.size / sizeof *symbols; i++) {
        const Elf64_Sym *s = &symbols[i];
        if (ELF64_ST_TYPE(s->st_info) != STT_FUNC || s->st_shndx == SHN_UNDEF)
            continue;
        e->functions = grow(e->functions, e->function_count, sizeof *e->functions);
        e->functions[e->function_count++] =
            (struct function){s->st_value, s->st_size, string_at(&strings, s->st_name), ELF64_ST_BIND(s->st_info)};
    }
    if (!e->function_count)
        return;
    qsort(e->functions, e->function_count, sizeof *e->functions, by_address);
    // Several names for one address: prefer a global one, then the first in the alphabet.
    e->resolvable = malloc(e->function_count * sizeof *e->resolvable);
    for (size_t i = 0; i < e->function_count; i++) {
        struct function *f = &e->functions[i], *last = &e->resolvable[e->resolvable_count - 1];
        if (!f->size)
            continue;
        if (!e->resolvable_count || last->address != f->address)
            e->resolvable[e->resolvable_count++] = *f;
        else if (last->binding != STB_GLOBAL && f->binding == STB_GLOBAL)
            *last = *f;
    }
}

struct elf *elf_open(const char *path) {
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    struct stat st;
    if (fd < 0)
        return NULL;
    void *data = MAP_FAILED;
    if (fstat(fd, &st) == 0 && st.st_size >= (off_t)sizeof(Elf64_Ehdr))
        data = mmap(NULL, st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (data == MAP_FAILED)
        return NULL;
    const Elf64_Ehdr *h = data;
    if (memcmp(h->e_ident, ELFMAG, SELFMAG) || h->e_ident[EI_CLASS] != ELFCLASS64) {
        munmap(data, st.st_size);
        return NULL;
    }
    struct elf *e = calloc(1, sizeof *e);
    e->path = strdup(path);
    e->data = data;
    e->size = st.st_size;
    e->machine = h->e_machine;
    load_functions(e);
    return e;
}

const struct function *elf_resolve(const struct elf *e, uint64_t address) {
    size_t low = 0, high = e->resolvable_count; // the first function after the address
    while (low < high) {
        size_t middle = (low + high) / 2;
        if (e->resolvable[middle].address <= address)
            low = middle + 1;
        else
            high = middle;
    }
    if (!low)
        return NULL;
    const struct function *f = &e->resolvable[low - 1];
    return address - f->address < f->size ? f : NULL;
}

uint64_t elf_address(const struct elf *e, uint64_t file_offset) {
    const Elf64_Ehdr *h = (const Elf64_Ehdr *)e->data;
    if (!inside(e, h->e_phoff, h->e_phnum * sizeof(Elf64_Phdr)))
        return file_offset;
    const Elf64_Phdr *p = (const Elf64_Phdr *)(e->data + h->e_phoff);
    for (size_t i = 0; i < h->e_phnum; i++)
        if (p[i].p_type == PT_LOAD && file_offset >= p[i].p_offset && file_offset - p[i].p_offset < p[i].p_filesz)
            return file_offset - p[i].p_offset + p[i].p_vaddr;
    return file_offset;
}
