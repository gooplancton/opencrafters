#include "profiler.h"

#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define INTERVAL 0.002 // seconds between samples

// --- stat

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

static double seconds(struct timeval t) { return t.tv_sec + t.tv_usec / 1e6; }

static int stat_command(FILE *out, char **command) {
    double begin = now();
    pid_t pid = fork();
    if (pid == 0) {
        execvp(command[0], command);
        fprintf(stderr, "%s: %s\n", command[0], strerror(errno));
        _exit(127);
    }
    int status;
    struct rusage usage;
    if (pid < 0 || wait4(pid, &status, 0, &usage) < 0)
        return 1;
    fprintf(out, "wall: %.3f\nuser: %.3f\nsys: %.3f\n", now() - begin, seconds(usage.ru_utime), seconds(usage.ru_stime));
    if (WIFSIGNALED(status))
        fprintf(out, "signal: %d\n", WTERMSIG(status));
    else
        fprintf(out, "exit: %d\n", WEXITSTATUS(status));
    return WIFSIGNALED(status) ? 128 + WTERMSIG(status) : WEXITSTATUS(status);
}

// --- Commands that sample a program

static struct counts samples;

static const char *function_name(const struct frame *f) {
    const struct function *function = f->elf ? elf_resolve(f->elf, f->address) : NULL;
    return function ? function->name : "??";
}

static struct frame snapshot;
static void keep_snapshot(struct frame *frames, size_t count, long syscall) {
    (void)count, (void)syscall;
    snapshot = frames[0];
}

static void count_function(struct frame *frames, size_t count, long syscall) {
    (void)count, (void)syscall;
    count_of(&samples, function_name(&frames[0]))->count++;
}

static void count_line(struct frame *frames, size_t count, long syscall) {
    (void)count, (void)syscall;
    const char *file = "??";
    int line = 0;
    if (frames[0].elf)
        elf_line(frames[0].elf, frames[0].address, &file, &line);
    char text[512];
    snprintf(text, sizeof text, "%s:%d", file, line);
    count_of(&samples, text)->count++;
}

static const char *syscall_name(long nr) {
    static char text[32];
    switch (nr) {
    case SYS_read: return "read";
    case SYS_write: return "write";
    case SYS_nanosleep: return "nanosleep";
    case SYS_clock_nanosleep: return "clock_nanosleep";
    case SYS_futex: return "futex";
    case SYS_wait4: return "wait4";
    case SYS_epoll_pwait: return "epoll_pwait";
    case SYS_ppoll: return "ppoll";
    case SYS_accept4: return "accept4";
    case SYS_recvfrom: return "recvfrom";
#ifdef SYS_epoll_wait // these are missing on arm64
    case SYS_epoll_wait: return "epoll_wait";
    case SYS_poll: return "poll";
    case SYS_select: return "select";
#endif
    }
    snprintf(text, sizeof text, "syscall_%ld", nr);
    return text;
}

static void count_stack(struct frame *frames, size_t count, long syscall) {
    static char text[MAX_FRAMES * 256];
    char *at = text, *end = text + sizeof text;
    for (size_t i = count; i-- > 0 && at < end - 300;)
        at += snprintf(at, 256, "%s%s", at == text ? "" : ";", function_name(&frames[i]));
    if (syscall >= 0)
        snprintf(at, 64, ";[%s]", syscall_name(syscall));
    count_of(&samples, text)->count++;
}

static int by_count(const void *a, const void *b) {
    const struct count *x = a, *y = b;
    return x->count != y->count ? (x->count > y->count ? -1 : 1) : strcmp(x->name, y->name);
}

static int by_name(const void *a, const void *b) {
    return strcmp(((const struct count *)a)->name, ((const struct count *)b)->name);
}

static void write_top(FILE *out) {
    long total = total_of(&samples);
    fprintf(out, "samples: %ld\n", total);
    if (samples.used)
        qsort(samples.items, samples.used, sizeof *samples.items, by_count);
    for (size_t i = 0; i < samples.used; i++)
        fprintf(out, "%.1f%% %ld %s\n", 100.0 * samples.items[i].count / total, samples.items[i].count, samples.items[i].name);
}

static void write_stacks(FILE *out) {
    if (samples.used)
        qsort(samples.items, samples.used, sizeof *samples.items, by_name);
    for (size_t i = 0; i < samples.used; i++)
        fprintf(out, "%s %ld\n", samples.items[i].name, samples.items[i].count);
}

static void write_snapshot(FILE *out) {
    if (!snapshot.address) {
        fprintf(out, "function: none\n");
        return;
    }
    const char *path = snapshot.elf ? snapshot.elf->path : "??", *slash = strrchr(path, '/');
    fprintf(out, "function: %s\nmodule: %s\n", function_name(&snapshot), slash ? slash + 1 : path);
}

// --- Commands that read addresses from stdin

static int for_addresses(const char *path, void (*print)(struct elf *e, uint64_t address)) {
    struct elf *e = elf_open(path);
    if (!e)
        return fprintf(stderr, "%s isn't a 64-bit ELF file\n", path), 1;
    char line[64];
    while (fgets(line, sizeof line, stdin))
        print(e, strtoull(line, NULL, 16));
    return 0;
}

static void print_resolved(struct elf *e, uint64_t address) {
    const struct function *f = elf_resolve(e, address);
    if (f)
        printf("%s+0x%lx\n", f->name, address - f->address);
    else
        printf("??\n");
}

static void print_fde(struct elf *e, uint64_t address) {
    const struct fde *f = elf_fde(e, address);
    if (f)
        printf("0x%lx-0x%lx\n", f->start, f->end);
    else
        printf("none\n");
}

static void print_rule(const char *name, struct rule r) {
    static const char *kinds[] = {"same", "", "undefined", "expr", "register"};
    if (r.kind == OFFSET)
        printf(" %s=cfa%+ld", name, r.offset);
    else
        printf(" %s=%s", name, kinds[r.kind]);
}

static void print_row(struct elf *e, uint64_t address) {
    struct row row;
    if (!elf_row(e, address, &row)) {
        printf("none\n");
        return;
    }
    bool arm = fp_register(e) == 29;
    if (row.cfa_register == -1)
        printf("cfa=expr");
    else if (row.cfa_register == sp_register(e))
        printf("cfa=%s%+ld", arm ? "sp" : "rsp", row.cfa_offset);
    else if (row.cfa_register == fp_register(e))
        printf("cfa=%s%+ld", arm ? "x29" : "rbp", row.cfa_offset);
    else
        printf("cfa=r%d%+ld", row.cfa_register, row.cfa_offset);
    print_rule(arm ? "x29" : "rbp", row.fp);
    print_rule("ra", row.ra);
    printf("\n");
}

static void print_line(struct elf *e, uint64_t address) {
    const char *file = "??";
    int line = 0;
    elf_line(e, address, &file, &line);
    printf("%s:%d\n", file, line);
}

static int symbols_command(const char *path) {
    struct elf *e = elf_open(path);
    if (!e)
        return fprintf(stderr, "%s isn't a 64-bit ELF file\n", path), 1;
    for (size_t i = 0; i < e->function_count; i++)
        printf("0x%lx %lu %s\n", e->functions[i].address, e->functions[i].size, e->functions[i].name);
    return 0;
}

// --- The command line

static int usage(void) {
    fprintf(stderr, "Usage: your_program.sh stat|snapshot|top|stacks|hot -o <file> [--after <ms>] [--wall] -- <command> [arguments...]\n"
                    "       your_program.sh symbols|resolve|fde|cfi|lines <ELF file>\n"
                    "       your_program.sh report|flamegraph|topdown <file>\n"
                    "       your_program.sh diff <before> <after>\n");
    return 1;
}

int main(int argc, char **argv) {
    if (argc < 3)
        return usage();
    const char *name = argv[1];
#define IS(s) (!strcmp(name, s))
    if (IS("symbols"))
        return symbols_command(argv[2]);
    if (IS("resolve"))
        return for_addresses(argv[2], print_resolved);
    if (IS("fde"))
        return for_addresses(argv[2], print_fde);
    if (IS("cfi"))
        return for_addresses(argv[2], print_row);
    if (IS("lines"))
        return for_addresses(argv[2], print_line);
    if (IS("report"))
        return report_command(argv[2]);
    if (IS("flamegraph"))
        return flamegraph_command(argv[2]);
    if (IS("topdown"))
        return topdown_command(argv[2]);
    if (IS("diff"))
        return argc == 4 ? diff_command(argv[2], argv[3]) : usage();

    const char *output = NULL;
    struct tracer t = {.interval = INTERVAL, .first = INTERVAL, .max_frames = 1};
    int i = 2;
    for (; i < argc && strcmp(argv[i], "--"); i++) {
        if (!strcmp(argv[i], "-o") && i + 1 < argc)
            output = argv[++i];
        else if (!strcmp(argv[i], "--after") && i + 1 < argc)
            t.first = atof(argv[++i]) / 1000;
        else if (!strcmp(argv[i], "--wall"))
            t.wall = true;
        else
            return usage();
    }
    if (!output || i + 1 >= argc)
        return usage();
    char **command = argv + i + 1;
    void (*write_profile)(FILE *) = write_top;
    if (IS("snapshot")) {
        t.once = true, t.sample = keep_snapshot, write_profile = write_snapshot;
    } else if (IS("top")) {
        t.sample = count_function;
    } else if (IS("hot")) {
        t.sample = count_line;
    } else if (IS("stacks")) {
        t.sample = count_stack, t.max_frames = MAX_FRAMES, write_profile = write_stacks;
    } else if (!IS("stat")) {
        return usage();
    }
    FILE *out = fopen(output, "we"); // e: the program doesn't inherit it
    if (!out)
        return perror(output), 1;
    int code;
    if (IS("stat")) {
        code = stat_command(out, command);
    } else {
        code = run_traced(command, &t);
        write_profile(out);
    }
    fclose(out);
    return code;
}
