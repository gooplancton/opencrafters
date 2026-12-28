// .debug_line, version 5: a program for a small machine, which prints a table
// of addresses and their source lines.
#include "profiler.h"

#include <stdlib.h>
#include <string.h>

struct line_row {
    uint64_t address;
    const char *file;
    int line;
};
struct sequence {
    uint64_t start, end;
    struct line_row *rows;
    size_t count;
};

static const char *base_name(const char *path) {
    const char *slash = strrchr(path, '/');
    return slash ? slash + 1 : path;
}

static const char *string_from(const struct section *s, uint64_t offset) {
    if (offset >= s->size)
        return "";
    struct reader r = {s->data + offset, s->data + s->size};
    return read_string(&r);
}

struct names {
    struct section line_str, str;
};

// Reads a table of directories or files. Returns the names, or NULL if there are none.
static const char **read_entries(struct reader *r, const struct names *names, uint64_t *count) {
    uint64_t formats[256][2];
    int format_count = read_uint(r, 1);
    for (int i = 0; i < format_count; i++) {
        formats[i][0] = read_uleb(r);
        formats[i][1] = read_uleb(r);
    }
    *count = read_uleb(r);
    if (*count > (size_t)(r->end - r->at))
        *count = 0;
    const char **found = calloc(*count + 1, sizeof *found);
    for (uint64_t i = 0; i < *count; i++)
        for (int k = 0; k < format_count; k++) {
            const char *text = "";
            switch (formats[k][1]) {
            case 0x1f: text = string_from(&names->line_str, read_uint(r, 4)); break;
            case 0x0e: text = string_from(&names->str, read_uint(r, 4)); break;
            case 0x08: text = read_string(r); break;
            case 0x0b: skip(r, 1); break;
            case 0x05: skip(r, 2); break;
            case 0x06: skip(r, 4); break;
            case 0x0f: read_uleb(r); break;
            case 0x1e: skip(r, 16); break; // a checksum
            }
            if (formats[k][0] == 1) // the path
                found[i] = base_name(text);
        }
    return found;
}

static void read_unit(struct elf *e, struct reader r, const struct names *names) {
    if (read_uint(&r, 2) != 5)
        return;
    skip(&r, 2); // sizes of addresses and segments
    uint64_t header = read_uint(&r, 4);
    struct reader program = r;
    skip(&program, header);
    uint64_t instruction = read_uint(&r, 1);
    skip(&r, 2);
    int8_t line_base = read_uint(&r, 1);
    uint8_t line_range = read_uint(&r, 1), opcode_base = read_uint(&r, 1);
    uint8_t operands[256] = {0};
    for (int i = 1; i < opcode_base; i++)
        operands[i] = read_uint(&r, 1);
    uint64_t count;
    free(read_entries(&r, names, &count)); // directories
    const char **files = read_entries(&r, names, &count);
    if (!line_range)
        return;

    const struct line_row start = {.line = 1};
    struct line_row now = start;
    uint64_t file = 1;
    struct sequence s = {0};
    r = program;
    while (r.at < r.end) {
        uint8_t op = read_uint(&r, 1);
        bool add = false;
        if (op >= opcode_base) { // a special opcode: advances both, and adds a row
            now.address += (op - opcode_base) / line_range * instruction;
            now.line += line_base + (op - opcode_base) % line_range;
            add = true;
        } else if (op == 0) {
            uint64_t size = read_uleb(&r);
            struct reader extended = r;
            skip(&r, size);
            uint8_t kind = read_uint(&extended, 1);
            if (kind == 1) { // end of the sequence
                if (s.count) {
                    s.start = s.rows[0].address, s.end = now.address;
                    e->sequences = grow(e->sequences, e->sequence_count, sizeof *e->sequences);
                    e->sequences[e->sequence_count++] = s;
                }
                s = (struct sequence){0};
                now = start, file = 1;
            } else if (kind == 2) {
                now.address = read_uint(&extended, 8);
            }
        } else if (op == 1) {
            add = true;
        } else if (op == 2) {
            now.address += read_uleb(&r) * instruction;
        } else if (op == 3) {
            now.line += read_sleb(&r);
        } else if (op == 4) {
            file = read_uleb(&r);
        } else if (op == 8) {
            now.address += (255 - opcode_base) / line_range * instruction;
        } else if (op == 9) {
            now.address += read_uint(&r, 2);
        } else {
            for (int i = 0; i < operands[op]; i++)
                read_uleb(&r);
        }
        if (add) {
            now.file = file < count ? files[file] : "??";
            s.rows = grow(s.rows, s.count, sizeof *s.rows);
            s.rows[s.count++] = now;
        }
    }
    free(files);
}

static int by_start(const void *a, const void *b) {
    const struct sequence *x = a, *y = b;
    return x->start < y->start ? -1 : x->start > y->start;
}

bool elf_line(struct elf *e, uint64_t address, const char **file, int *line) {
    if (!e->lines_loaded) {
        e->lines_loaded = true;
        struct section s;
        struct names names = {0};
        if (!elf_section(e, ".debug_line_str", &names.line_str))
            names.line_str.size = 0;
        if (!elf_section(e, ".debug_str", &names.str))
            names.str.size = 0;
        if (elf_section(e, ".debug_line", &s)) {
            struct reader r = {s.data, s.data + s.size};
            while (r.at < r.end) {
                uint32_t length = read_uint(&r, 4);
                struct reader unit = r;
                skip(&r, length);
                unit.end = r.at;
                read_unit(e, unit, &names);
            }
        }
        if (e->sequence_count)
            qsort(e->sequences, e->sequence_count, sizeof *e->sequences, by_start);
    }
    size_t low = 0, high = e->sequence_count;
    while (low < high) {
        size_t middle = (low + high) / 2;
        if (e->sequences[middle].start <= address)
            low = middle + 1;
        else
            high = middle;
    }
    if (!low || address >= e->sequences[low - 1].end)
        return false;
    const struct sequence *s = &e->sequences[low - 1];
    for (low = 0, high = s->count; low < high;) {
        size_t middle = (low + high) / 2;
        if (s->rows[middle].address <= address)
            low = middle + 1;
        else
            high = middle;
    }
    *file = s->rows[low - 1].file;
    *line = s->rows[low - 1].line;
    return true;
}
