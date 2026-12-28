// Reporting, checked allocations, and tracing for driver.c. Everything here
// avoids malloc: only the scenarios themselves call it.

#define HUGE (2ul << 20)
#define MIB (1l << 20)

// --- Reporting. Each line on stdout starts with a letter for tester.py:
// I(nfo), S(uccess), F(ailure), D(etails of a failure).

static void vreport(char kind, const char *format, va_list args) {
    char line[1024];
    line[0] = kind, line[1] = ' ';
    int n = 2 + vsnprintf(line + 2, sizeof line - 4, format, args);
    if (n > (int)sizeof line - 2)
        n = sizeof line - 2;
    line[n++] = '\n';
    if (write(1, line, n) < 0)
        _exit(3);
}

#define REPORTER(name, kind, then)                                    \
    __attribute__((format(printf, 1, 2))) static void name(const char *format, ...) { \
        va_list args;                                                 \
        va_start(args, format);                                       \
        vreport(kind, format, args);                                  \
        va_end(args);                                                 \
        then;                                                         \
    }
REPORTER(info, 'I', )
REPORTER(success, 'S', )
REPORTER(detail, 'D', )
REPORTER(fail, 'F', _exit(1))

// What the program is doing, for the message after a crash.
static __thread struct { const char *call; const void *ptr; size_t a, b; } doing;
#define DOING(name, p, x, y) (doing.call = name, doing.ptr = p, doing.a = x, doing.b = y)

static const char *doing_text(void) {
    static char text[128];
    const char *c = doing.call;
    if (!c)
        return "outside of a call to your allocator";
    if (!strcmp(c, "malloc"))
        snprintf(text, sizeof text, "during malloc(%zu)", doing.a);
    else if (!strcmp(c, "free"))
        snprintf(text, sizeof text, "during free(%p)", doing.ptr);
    else if (!strcmp(c, "realloc"))
        snprintf(text, sizeof text, "during realloc(%p, %zu)", doing.ptr, doing.a);
    else if (!strcmp(c, "malloc_usable_size"))
        snprintf(text, sizeof text, "during malloc_usable_size(%p)", doing.ptr);
    else if (*c == '-')
        snprintf(text, sizeof text, "%s", c + 1);
    else
        snprintf(text, sizeof text, "during %s(%zu, %zu)", c, doing.a, doing.b);
    return text;
}

static void on_crash(int sig, siginfo_t *si, void *context) {
    uintptr_t sp = 0, addr = (uintptr_t)si->si_addr;
#if defined(__x86_64__)
    sp = ((ucontext_t *)context)->uc_mcontext.gregs[REG_RSP];
#elif defined(__aarch64__)
    sp = ((ucontext_t *)context)->uc_mcontext.sp;
#endif
    const char *name = sig == SIGSEGV ? "SIGSEGV" : sig == SIGBUS ? "SIGBUS" : sig == SIGFPE ? "SIGFPE" : sig == SIGILL ? "SIGILL" : "SIGABRT";
    if (sig == SIGSEGV && addr + 65536 > sp && addr < sp + 65536 && addr % 65536 != 0)
        fail("The program ran out of stack %s. Does your allocator call a function that calls malloc, or itself, without end?", doing_text());
    if (sig == SIGSEGV || sig == SIGBUS)
        fail("The program crashed with %s %s: it accessed address %p", name, doing_text(), si->si_addr);
    fail("The program crashed with %s %s", name, doing_text());
}

static void *map_pages(size_t size) {
    void *p = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    if (p == MAP_FAILED)
        fail("The tester couldn't map %zu bytes. Is the machine out of memory, or did your allocator create more than 65,530 mappings?", size);
    return p;
}

static void catch_crashes(void) {
    stack_t alt = {.ss_sp = map_pages(65536), .ss_size = 65536};
    sigaltstack(&alt, NULL);
    struct sigaction sa = {.sa_sigaction = on_crash, .sa_flags = SA_SIGINFO | SA_ONSTACK | SA_RESETHAND};
    int signals[] = {SIGSEGV, SIGBUS, SIGFPE, SIGILL, SIGABRT};
    for (int i = 0; i < 5; i++)
        sigaction(signals[i], &sa, NULL);
}

// Checks that the player's library, and not libc, provides these functions.
static void *need(const char *name) {
    void *f = dlsym(RTLD_DEFAULT, name);
    Dl_info at;
    const char *library = getenv("LD_PRELOAD");
    if (!library)
        return f; // running with libc's malloc, for comparison
    if (!f || !dladdr(f, &at) || strcmp(at.dli_fname, library))
        fail("Your library doesn't export a function named `%s`", name);
    return f;
}

// --- Random numbers

static __thread uint64_t seed;

static uint64_t rnd(void) {
    seed ^= seed << 13;
    seed ^= seed >> 7;
    seed ^= seed << 17;
    return seed * 0x2545f4914f6cdd1dull >> 11;
}
static size_t below(size_t n) { return rnd() % n; }
static size_t between(size_t lo, size_t hi) { return lo + below(hi - lo + 1); }

// Mostly small, sometimes larger: like the sizes in real programs.
static size_t random_size(void) {
    size_t k = below(100);
    return k < 60 ? between(1, 128) : k < 90 ? between(129, 2048) : k < 99 ? between(2049, 20000) : between(20001, 300000);
}

#define SHUFFLE(array, n)                 \
    for (size_t i_ = (n); i_ > 1; i_--) { \
        size_t j_ = below(i_);            \
        __auto_type t_ = (array)[i_ - 1]; \
        (array)[i_ - 1] = (array)[j_];    \
        (array)[j_] = t_;                 \
    }

// --- Memory use

static long statm(int field) {
    char text[256] = {0};
    int fd = open("/proc/self/statm", O_RDONLY);
    if (read(fd, text, sizeof text - 1) < 0)
        fail("can't read /proc/self/statm");
    close(fd);
    char *p = text;
    for (long v = strtol(p, &p, 10);; v = strtol(p, &p, 10))
        if (field-- == 0)
            return v * sysconf(_SC_PAGESIZE);
}
static long rss(void) { return statm(1); }
static long mapped(void) { return statm(0); }

static double mib(long bytes) { return bytes < 0 ? 0 : (double)bytes / MIB; }

// Commas make large numbers readable: 1,234,567.
static const char *num(long n) {
    static __thread char texts[8][32];
    static __thread int next;
    char digits[32], *out = texts[next++ % 8], *o = out;
    int len = snprintf(digits, sizeof digits, "%ld", n);
    for (int i = 0; i < len; i++) {
        *o++ = digits[i];
        if ((len - 1 - i) % 3 == 0 && i < len - 1 && digits[i] != '-')
            *o++ = ',';
    }
    *o = 0;
    return out;
}

// --- Checked blocks: filled with a pattern that is verified later

struct block { unsigned char *p; size_t size; uint64_t id; };

static __thread uint64_t next_id = 1;
#define WORD(id, i) (((id) + (i)) * 0x9e3779b97f4a7c15ull)

static void fill(struct block *b) {
    DOING("-while writing to a block that your allocator returned", b->p, 0, 0);
    size_t i = 0;
    for (; i + 8 <= b->size; i += 8) {
        uint64_t w = WORD(b->id, i);
        memcpy(b->p + i, &w, 8);
    }
    uint64_t w = WORD(b->id, i);
    memcpy(b->p + i, &w, b->size - i);
    doing.call = NULL;
}

// The offset of the first wrong byte among the first n, or -1.
static long wrong_byte(const struct block *b, size_t n) {
    DOING("-while reading a block that is still in use", b->p, 0, 0);
    for (size_t i = 0; i < n; i += 8) {
        uint64_t w = WORD(b->id, i), got = w;
        size_t len = n - i < 8 ? n - i : 8;
        memcpy(&got, b->p + i, len);
        if (got != w)
            for (size_t k = 0; k < len; k++)
                if (((unsigned char *)&got)[k] != ((unsigned char *)&w)[k])
                    return i + k;
    }
    doing.call = NULL;
    return -1;
}

static void check(const struct block *b) {
    long at = wrong_byte(b, b->size);
    if (at >= 0)
        fail("Byte %ld of a block of %zu bytes at %p changed while the block was in use. "
             "Does it overlap another block, or did your allocator write its bookkeeping there?", at, b->size, (void *)b->p);
}

static void check_pointer(const char *call, void *p, size_t size, size_t align) {
    if (!p)
        fail("%s returned NULL for a size of %zu", call, size);
    if ((uintptr_t)p % align)
        fail("%s returned %p for a size of %zu, which isn't a multiple of %zu", call, p, size, align);
}

static void *checked_malloc(size_t size) {
    DOING("malloc", NULL, size, 0);
    void *p = malloc(size);
    doing.call = NULL;
    check_pointer("malloc", p, size, 16);
    return p;
}

static void checked_free(void *p) {
    DOING("free", p, 0, 0);
    free(p);
    doing.call = NULL;
}

static struct block new_block(size_t size) {
    struct block b = {checked_malloc(size), size, next_id++ * 1000003};
    fill(&b);
    return b;
}

static void show_overlap(const struct block *a, const struct block *b);

static void check_overlap(const struct block *blocks, size_t n, const struct block *b) {
    for (size_t i = 0; i < n; i++)
        if (blocks[i].p && &blocks[i] != b && b->p < blocks[i].p + blocks[i].size && blocks[i].p < b->p + b->size) {
            show_overlap(b, &blocks[i]);
            fail("malloc(%zu) returned %p, but that overlaps the block of %zu bytes at %p, which is still in use",
                 b->size, (void *)b->p, blocks[i].size, (void *)blocks[i].p);
        }
}

// --- Tracing: a forked child runs the scenario, and the parent watches it

struct trace {
    volatile int phase; // 1 while measuring
    long steps, syscalls;
    const char *atomic;
    long nr[64];
    unsigned long args[64][2];
};
static struct trace *trace;

static void measure_begin(void) {
    raise(SIGSTOP);
    trace->phase = 1;
}
static void measure_end(void) { trace->phase = 2; }

// Does the instruction at pc do an atomic read-modify-write?
static int is_atomic(const unsigned char *pc) {
#if defined(__x86_64__)
    int lock = 0;
    for (;; pc++) {
        if (*pc == 0xf0)
            lock = 1;
        else if (!(*pc == 0x66 || *pc == 0x67 || *pc == 0xf2 || *pc == 0xf3 || *pc == 0x2e || *pc == 0x36 ||
                   *pc == 0x3e || *pc == 0x26 || *pc == 0x64 || *pc == 0x65 || (*pc & 0xf0) == 0x40))
            break;
    }
    return lock || ((*pc == 0x86 || *pc == 0x87) && pc[1] < 0xc0); // xchg with memory always locks
#elif defined(__aarch64__)
    uint32_t w;
    memcpy(&w, pc, 4);
    if ((w & 0x3f000000) == 0x08000000) // exclusive loads and stores, and compare-and-swap
        return !(w & 0x00800000) || (w & 0x00200000);
    return (w & 0x3b200c00) == 0x38200000; // ldadd, swp, ...
#else
    (void)pc;
    return 0;
#endif
}

static uintptr_t child_pc(pid_t pid) {
    struct user_regs_struct regs;
    struct iovec io = {&regs, sizeof regs};
    ptrace(PTRACE_GETREGSET, pid, (void *)(uintptr_t)NT_PRSTATUS, &io);
#if defined(__x86_64__)
    return regs.rip;
#else
    return regs.pc;
#endif
}

enum { STEPS = PTRACE_SINGLESTEP, SYSCALLS = PTRACE_SYSCALL };

// Runs scenario() in a child, and counts instructions or system calls between
// measure_begin() and measure_end(). Gives up counting steps at the limit.
static void run_traced(void (*scenario)(void), int mode, long limit) {
    trace = mmap(NULL, sizeof *trace, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    pid_t pid = fork();
    if (pid == 0) {
        ptrace(PTRACE_TRACEME, 0, 0, 0);
        raise(SIGSTOP);
        scenario();
        _exit(0);
    }
    int status, stops = 0, entering = 1;
    if (waitpid(pid, &status, 0) < 0 || !WIFSTOPPED(status))
        fail("The tester couldn't trace a process");
    ptrace(PTRACE_SETOPTIONS, pid, 0, PTRACE_O_EXITKILL | PTRACE_O_TRACESYSGOOD);
    long sig = 0;
    while (trace->phase != 2) {
        if (trace->phase == 1 && mode == STEPS) {
            const unsigned char *pc = (const unsigned char *)child_pc(pid);
            trace->steps++;
            if (!trace->atomic && is_atomic(pc)) {
                Dl_info at;
                trace->atomic = dladdr(pc, &at) && at.dli_sname ? at.dli_sname : "a function in your library";
            }
            if (trace->steps > limit)
                break;
        }
        ptrace(stops ? (enum __ptrace_request)mode : PTRACE_CONT, pid, 0, sig);
        waitpid(pid, &status, 0);
        if (!WIFSTOPPED(status)) {
            if (trace->phase == 2)
                break;
            _exit(1); // the child has reported what went wrong
        }
        sig = WSTOPSIG(status);
        if (sig == SIGSTOP) {
            stops++;
            sig = 0;
        } else if (sig == SIGTRAP) {
            sig = 0;
        } else if (sig == (SIGTRAP | 0x80)) {
            sig = 0;
            struct ptrace_syscall_info call;
            ptrace(PTRACE_GET_SYSCALL_INFO, pid, (void *)sizeof call, &call);
            entering = call.op == PTRACE_SYSCALL_INFO_ENTRY;
            if (entering && trace->phase == 1) {
                if (trace->syscalls < 64) {
                    trace->nr[trace->syscalls] = call.entry.nr;
                    trace->args[trace->syscalls][0] = call.entry.args[0];
                    trace->args[trace->syscalls][1] = call.entry.args[1];
                }
                trace->syscalls++;
            }
        }
    }
    kill(pid, SIGKILL);
    waitpid(pid, &status, 0);
}

static const char *syscall_name(long nr) {
    static char text[32];
    switch (nr) {
    case SYS_mmap: return "mmap";
    case SYS_munmap: return "munmap";
    case SYS_mremap: return "mremap";
    case SYS_madvise: return "madvise";
    case SYS_mprotect: return "mprotect";
    case SYS_brk: return "brk";
    case SYS_futex: return "futex";
    }
    snprintf(text, sizeof text, "system call %ld", nr);
    return text;
}

static void show_syscalls(void) {
    detail("The first ones:");
    for (long i = 0; i < trace->syscalls && i < 8; i++)
        detail("    %s", syscall_name(trace->nr[i]));
}
