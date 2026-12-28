#include "profiler.h"

#include <elf.h>
#include <stdlib.h>
#include <string.h>
#include <sys/uio.h>

// The instructions of an unwind table.
enum {
    DW_CFA_advance_loc1 = 2, DW_CFA_advance_loc2, DW_CFA_advance_loc4, DW_CFA_offset_extended,
    DW_CFA_restore_extended, DW_CFA_undefined, DW_CFA_same_value, DW_CFA_register,
    DW_CFA_remember_state, DW_CFA_restore_state, DW_CFA_def_cfa, DW_CFA_def_cfa_register,
    DW_CFA_def_cfa_offset, DW_CFA_def_cfa_expression, DW_CFA_expression, DW_CFA_offset_extended_sf,
    DW_CFA_def_cfa_sf, DW_CFA_def_cfa_offset_sf, DW_CFA_val_expression = 0x16, DW_CFA_GNU_args_size = 0x2e,
};

int sp_register(const struct elf *e) { return e->machine == EM_AARCH64 ? 31 : 7; }
int fp_register(const struct elf *e) { return e->machine == EM_AARCH64 ? 29 : 6; }

// --- .eh_frame

struct cie {
    uint64_t code_align;
    int64_t data_align;
    uint64_t ra;
    uint8_t encoding;
    struct reader code;
};

static uint64_t read_pointer(struct reader *r, uint8_t encoding, const struct section *s) {
    uint64_t here = s->address + (r->at - s->data), value;
    switch (encoding & 0x0f) {
    case 0x01: value = read_uleb(r); break;
    case 0x02: value = read_uint(r, 2); break;
    case 0x03: value = read_uint(r, 4); break;
    case 0x09: value = read_sleb(r); break;
    case 0x0a: value = (int64_t)(int16_t)read_uint(r, 2); break;
    case 0x0b: value = (int64_t)(int32_t)read_uint(r, 4); break;
    default: value = read_uint(r, 8);
    }
    return (encoding & 0x70) == 0x10 ? value + here : value; // 0x10: relative to its own address
}

// `at` is the CIE after its length.
static struct cie read_cie(const struct section *s, const uint8_t *at) {
    struct reader length = {at - 4, s->data + s->size};
    struct reader r = {at, at + read_uint(&length, 4)};
    struct cie c = {0};
    skip(&r, 5); // the ID, which is 0, and the version
    const char *augmentation = read_string(&r);
    c.code_align = read_uleb(&r);
    c.data_align = read_sleb(&r);
    c.ra = read_uleb(&r);
    if (*augmentation == 'z') {
        uint64_t size = read_uleb(&r);
        struct reader extra = r;
        skip(&r, size);
        while (*++augmentation) {
            if (*augmentation == 'R')
                c.encoding = read_uint(&extra, 1);
            else if (*augmentation == 'L')
                skip(&extra, 1);
            else if (*augmentation == 'P')
                read_pointer(&extra, read_uint(&extra, 1), s);
        }
    }
    c.code = r;
    return c;
}

static int by_start(const void *a, const void *b) {
    const struct fde *x = a, *y = b;
    return x->start < y->start ? -1 : x->start > y->start;
}

static void load_fdes(struct elf *e) {
    struct section s;
    e->fdes_loaded = true;
    if (!elf_section(e, ".eh_frame", &s))
        return;
    struct reader r = {s.data, s.data + s.size};
    for (;;) {
        uint32_t length = read_uint(&r, 4);
        if (!length || length > (size_t)(r.end - r.at))
            break;
        struct reader entry = {r.at, r.at + length};
        skip(&r, length);
        const uint8_t *id_at = entry.at;
        uint32_t id = read_uint(&entry, 4);
        if (id == 0 || id > (size_t)(id_at - s.data)) // a CIE. FDEs have the distance to theirs here.
            continue;
        struct fde f = {.cie = id_at - id + 4};
        struct cie c = read_cie(&s, f.cie);
        f.start = read_pointer(&entry, c.encoding, &s);
        f.end = f.start + read_pointer(&entry, c.encoding & 0x0f, &s);
        skip(&entry, read_uleb(&entry));
        f.code = entry;
        e->fdes = grow(e->fdes, e->fde_count, sizeof *e->fdes);
        e->fdes[e->fde_count++] = f;
    }
    if (e->fde_count)
        qsort(e->fdes, e->fde_count, sizeof *e->fdes, by_start);
}

const struct fde *elf_fde(struct elf *e, uint64_t address) {
    if (!e->fdes_loaded)
        load_fdes(e);
    size_t low = 0, high = e->fde_count;
    while (low < high) {
        size_t middle = (low + high) / 2;
        if (e->fdes[middle].start <= address)
            low = middle + 1;
        else
            high = middle;
    }
    return low && address < e->fdes[low - 1].end ? &e->fdes[low - 1] : NULL;
}

struct machine {
    struct row row, initial, stack[16];
    int depth;
    uint64_t at;
};

static struct rule *rule_of(struct row *row, uint64_t reg, const struct elf *e, const struct cie *c) {
    static struct rule ignored;
    return reg == c->ra ? &row->ra : reg == (uint64_t)fp_register(e) ? &row->fp : &ignored;
}

// Runs instructions until the address in the program passes `target`.
static void run(struct machine *m, struct reader r, const struct elf *e, const struct cie *c, uint64_t target) {
    struct row *row = &m->row;
    while (r.at < r.end) {
        uint8_t op = read_uint(&r, 1), low = op & 0x3f;
        uint64_t advance = 0, reg;
        if (op >> 6 == 1) {
            advance = low;
        } else if (op >> 6 == 2) {
            *rule_of(row, low, e, c) = (struct rule){OFFSET, (int64_t)read_uleb(&r) * c->data_align};
        } else if (op >> 6 == 3) {
            *rule_of(row, low, e, c) = *rule_of(&m->initial, low, e, c);
        } else {
            switch (op) {
            case DW_CFA_advance_loc1: advance = read_uint(&r, 1); break;
            case DW_CFA_advance_loc2: advance = read_uint(&r, 2); break;
            case DW_CFA_advance_loc4: advance = read_uint(&r, 4); break;
            case DW_CFA_offset_extended:
                reg = read_uleb(&r);
                *rule_of(row, reg, e, c) = (struct rule){OFFSET, (int64_t)read_uleb(&r) * c->data_align};
                break;
            case DW_CFA_offset_extended_sf:
                reg = read_uleb(&r);
                *rule_of(row, reg, e, c) = (struct rule){OFFSET, read_sleb(&r) * c->data_align};
                break;
            case DW_CFA_restore_extended:
                reg = read_uleb(&r);
                *rule_of(row, reg, e, c) = *rule_of(&m->initial, reg, e, c);
                break;
            case DW_CFA_undefined: *rule_of(row, read_uleb(&r), e, c) = (struct rule){UNDEFINED, 0}; break;
            case DW_CFA_same_value: *rule_of(row, read_uleb(&r), e, c) = (struct rule){SAME, 0}; break;
            case DW_CFA_register:
                reg = read_uleb(&r);
                read_uleb(&r);
                *rule_of(row, reg, e, c) = (struct rule){REGISTER, 0};
                break;
            case DW_CFA_remember_state:
                if (m->depth < 16)
                    m->stack[m->depth++] = *row;
                break;
            case DW_CFA_restore_state:
                if (m->depth)
                    *row = m->stack[--m->depth];
                break;
            case DW_CFA_def_cfa:
                row->cfa_register = read_uleb(&r);
                row->cfa_offset = read_uleb(&r);
                break;
            case DW_CFA_def_cfa_sf:
                row->cfa_register = read_uleb(&r);
                row->cfa_offset = read_sleb(&r) * c->data_align;
                break;
            case DW_CFA_def_cfa_register: row->cfa_register = read_uleb(&r); break;
            case DW_CFA_def_cfa_offset: row->cfa_offset = read_uleb(&r); break;
            case DW_CFA_def_cfa_offset_sf: row->cfa_offset = read_sleb(&r) * c->data_align; break;
            case DW_CFA_def_cfa_expression:
                row->cfa_register = -1;
                skip(&r, read_uleb(&r));
                break;
            case DW_CFA_expression:
            case DW_CFA_val_expression:
                *rule_of(row, read_uleb(&r), e, c) = (struct rule){EXPRESSION, 0};
                skip(&r, read_uleb(&r));
                break;
            case DW_CFA_GNU_args_size: read_uleb(&r); break;
            }
            // Everything else has no operands: padding, and on arm64 the signing of return addresses.
        }
        m->at += advance * c->code_align;
        if (m->at > target)
            return;
    }
}

bool elf_row(struct elf *e, uint64_t address, struct row *row) {
    const struct fde *f = elf_fde(e, address);
    struct section s;
    if (!f || !elf_section(e, ".eh_frame", &s))
        return false;
    struct cie c = read_cie(&s, f->cie);
    struct machine m = {.at = f->start};
    run(&m, c.code, e, &c, address);
    m.initial = m.row;
    run(&m, f->code, e, &c, address);
    *row = m.row;
    return true;
}

// --- The modules of a process

static struct elf *open_cached(const char *path) {
    static struct {
        char *path;
        struct elf *elf;
    } *files;
    static size_t count;
    for (size_t i = 0; i < count; i++)
        if (!strcmp(files[i].path, path))
            return files[i].elf;
    files = grow(files, count, sizeof *files);
    files[count].path = strdup(path);
    return files[count++].elf = elf_open(path);
}

void process_load_modules(struct process *p) {
    char path[64], line[4600];
    snprintf(path, sizeof path, "/proc/%d/maps", p->pid);
    FILE *f = fopen(path, "re");
    if (!f)
        return;
    p->module_count = 0;
    while (fgets(line, sizeof line, f)) {
        struct module m = {0};
        char permissions[5];
        int name = 0;
        if (sscanf(line, "%lx-%lx %4s %lx %*s %*s %n", &m.start, &m.end, permissions, &m.offset, &name) < 4 || permissions[2] != 'x')
            continue;
        line[strcspn(line, "\n")] = 0;
        if (name && line[name] == '/')
            m.elf = open_cached(line + name);
        p->modules = grow(p->modules, p->module_count, sizeof *p->modules);
        p->modules[p->module_count++] = m;
    }
    fclose(f);
}

static const struct module *module_at(struct process *p, uint64_t pc) {
    for (int attempt = 0; attempt < 2; attempt++) {
        for (size_t i = 0; i < p->module_count; i++)
            if (pc >= p->modules[i].start && pc < p->modules[i].end)
                return &p->modules[i];
        if (attempt == 0)
            process_load_modules(p); // it may have loaded a library since
    }
    return NULL;
}

// --- Walking the stack

// Reads the stack in larger pieces: a system call for each word would be slow.
struct stack_reader {
    pid_t pid;
    uint64_t start;
    size_t size;
    uint8_t data[16384];
};

static bool read_word(struct stack_reader *s, uint64_t address, uint64_t *out) {
    if (address < s->start || address + 8 > s->start + s->size) {
        // Up to the end of a page, since the next one may not exist.
        for (size_t want = sizeof s->data; want >= 4096; want = want == 4096 ? 0 : 4096) {
            size_t size = want - address % 4096;
            struct iovec local = {s->data, size}, remote = {(void *)address, size};
            ssize_t n = process_vm_readv(s->pid, &local, 1, &remote, 1, 0);
            s->start = address, s->size = n > 0 ? n : 0;
            if (s->size >= 8)
                break;
        }
        if (s->size < 8)
            return false;
    }
    memcpy(out, s->data + (address - s->start), 8);
    return true;
}

size_t unwind(struct process *p, struct registers regs, struct frame *frames, size_t max) {
    static struct stack_reader stack;
    stack.pid = p->pid, stack.size = 0;
    size_t count = 0;
    while (count < max) {
        // A return address is after the call. The call itself is what we want,
        // it could be the last instruction of its function.
        uint64_t pc = count ? regs.pc - 1 : regs.pc;
        // Only the first address is certain. Garbage isn't a reason to read all modules again.
        const struct module *m = module_at(p, pc);
        if (!m && count)
            break;
        struct frame *f = &frames[count++];
        *f = (struct frame){m ? m->elf : NULL, pc};
        if (f->elf)
            f->address = elf_address(f->elf, pc - m->start + m->offset);

        struct registers caller = {0};
        struct row row;
        bool known = f->elf && elf_row(f->elf, f->address, &row);
        if (known && (row.cfa_register == sp_register(f->elf) || row.cfa_register == fp_register(f->elf))) {
            uint64_t cfa = (row.cfa_register == sp_register(f->elf) ? regs.sp : regs.fp) + row.cfa_offset;
            if (cfa < regs.sp || (count > 1 && cfa == regs.sp))
                break;
            if (row.ra.kind == OFFSET) {
                if (!read_word(&stack, cfa + row.ra.offset, &caller.pc))
                    break;
            } else if (row.ra.kind == SAME && count == 1) {
                caller.pc = regs.lr; // arm64: still in its register
            } else {
                break; // undefined: the first function of a thread
            }
            caller.fp = regs.fp;
            if (row.fp.kind == OFFSET && !read_word(&stack, cfa + row.fp.offset, &caller.fp))
                break;
            caller.sp = cfa;
        } else {
            if (regs.fp < regs.sp || regs.fp % 8 || !read_word(&stack, regs.fp, &caller.fp) || !read_word(&stack, regs.fp + 8, &caller.pc))
                break;
            caller.sp = regs.fp + 16;
        }
#ifdef __aarch64__
        caller.pc &= 0xffffffffffff; // the upper bits can hold a signature
#endif
        if (!caller.pc)
            break;
        regs = caller;
    }
    return count;
}
