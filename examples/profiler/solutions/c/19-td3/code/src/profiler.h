// How the pieces fit together:
//
//   main.c      reads the command line, and writes the profiles.
//   tracer.c    starts a program, and stops its threads to take samples.
//   unwind.c    finds the callers of a function, with .eh_frame or frame pointers.
//   elf.c       reads executables and libraries: sections and symbols.
//   lines.c     reads .debug_line: which source line an instruction belongs to.
//   report.c    commands that work on profiles, not on programs.
//   util.c      memory, reading numbers, and counting strings.
#ifndef PROFILER_H
#define PROFILER_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/types.h>

// --- util.c

void *grow(void *array, size_t count, size_t size); // makes room for at least one more element

// Reads numbers from bytes. Past the end, everything is 0.
struct reader {
    const uint8_t *at, *end;
};
uint64_t read_uint(struct reader *r, int bytes);
uint64_t read_uleb(struct reader *r);
int64_t read_sleb(struct reader *r);
const char *read_string(struct reader *r);
void skip(struct reader *r, uint64_t bytes);

struct count {
    char *name;
    long count, extra;
};
struct counts {
    struct count *items;
    size_t used, slots;
    uint32_t *index; // hash table: number of the item + 1
};
struct count *count_of(struct counts *c, const char *name); // adds it, if it's new
long total_of(const struct counts *c);

// --- elf.c

struct function {
    uint64_t address, size;
    const char *name;
    int binding;
};
struct section {
    uint64_t address;
    const uint8_t *data;
    size_t size;
    uint32_t link; // the section with the names, for symbols
};
struct fde;
struct sequence;
struct elf {
    char *path;
    const uint8_t *data;
    size_t size;
    int machine;
    struct function *functions; // sorted by address
    size_t function_count;
    struct function *resolvable; // the best name for each address, with a size
    size_t resolvable_count;
    struct fde *fdes; // sorted by address
    size_t fde_count;
    bool fdes_loaded;
    struct sequence *sequences; // sorted by address
    size_t sequence_count;
    bool lines_loaded;
};
struct elf *elf_open(const char *path); // NULL if it isn't a 64-bit ELF file
bool elf_section(const struct elf *e, const char *name, struct section *out);
const struct function *elf_resolve(const struct elf *e, uint64_t address);
// From a position in the file to the address that symbols and debug info use.
uint64_t elf_address(const struct elf *e, uint64_t file_offset);

// --- lines.c

bool elf_line(struct elf *e, uint64_t address, const char **file, int *line);

// --- unwind.c

enum rule_kind { SAME, OFFSET, UNDEFINED, EXPRESSION, REGISTER };
struct rule {
    enum rule_kind kind;
    int64_t offset; // from the CFA
};
struct row {
    int cfa_register; // -1: an expression
    int64_t cfa_offset;
    struct rule fp, ra;
};
struct fde {
    uint64_t start, end;
    const uint8_t *cie; // its content, after the length
    struct reader code;
};
const struct fde *elf_fde(struct elf *e, uint64_t address);
bool elf_row(struct elf *e, uint64_t address, struct row *row);
int sp_register(const struct elf *e);
int fp_register(const struct elf *e);

struct module {
    uint64_t start, end, offset;
    struct elf *elf; // NULL if there's no file
};
struct process {
    pid_t pid;
    struct module *modules;
    size_t module_count;
};
struct frame {
    struct elf *elf; // NULL if unknown
    uint64_t address; // in the file. For callers, inside of the call instruction.
};
struct registers {
    uint64_t pc, sp, fp, lr; // lr: only on arm64
};
#define MAX_FRAMES 1024
void process_load_modules(struct process *p);
size_t unwind(struct process *p, struct registers regs, struct frame *frames, size_t max);

// --- tracer.c

struct tracer {
    double interval;  // seconds between samples
    double first;     // when to take the first one
    bool once;        // only one sample, of the main thread
    bool wall;        // also sample threads that wait
    size_t max_frames;
    // syscall is -1, unless the thread waits in one
    void (*sample)(struct frame *frames, size_t count, long syscall);
};
int run_traced(char **command, const struct tracer *t); // returns the exit code

// --- report.c

int report_command(const char *path);
int flamegraph_command(const char *path);
int diff_command(const char *before, const char *after);
int topdown_command(const char *path);

#endif
