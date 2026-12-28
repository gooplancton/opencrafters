"""Writes the C programs that get profiled. They have different function names
and shares on every run, and measure for themselves where their time goes."""

import os
import subprocess

VERBS = "parse load merge hash pack scan route blend index decode price score filter render encode verify".split()
NOUNS = "header order table packet image record token block matrix signal ledger vertex ticket frame".split()

PRELUDE = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

typedef unsigned int u32;
volatile u32 sink;
#define FN __attribute__((noipa))
#define STEP(x) (((x) * 1664525u + 1013904223u) ^ ((x) >> 7))
// GCC gives small functions no stack frame, even with -fno-omit-frame-pointer, unless they need it.
#ifdef FRAMES
#define FRAME __asm__ volatile("" : : "r"(__builtin_frame_address(0)));
#else
#define FRAME
#endif
#define WORK(n) FRAME u32 x = (u32)(n); for (long i = 0; i < (n) * 100000L; i++) x = STEP(x); sink += x;

static double seconds(clockid_t clock) {
    struct timespec t;
    clock_gettime(clock, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}
#define CPU seconds(CLOCK_THREAD_CPUTIME_ID)
#define WALL seconds(CLOCK_MONOTONIC)

static struct { const char *key; double time, wall; } truth[100];
static pthread_mutex_t truth_lock = PTHREAD_MUTEX_INITIALIZER;
static void note2(const char *key, double time, double wall) {
    pthread_mutex_lock(&truth_lock);
    int i = 0;
    while (truth[i].key && strcmp(truth[i].key, key)) i++;
    truth[i].key = key, truth[i].time += time, truth[i].wall += wall;
    pthread_mutex_unlock(&truth_lock);
}
#define note(key, time) note2(key, time, time)
static void write_truth(void) {
    FILE *f = fopen(getenv("TRUTH"), "w");
    for (int i = 0; truth[i].key; i++) fprintf(f, "%s %.6f %.6f\n", truth[i].key, truth[i].time, truth[i].wall);
    fclose(f);
}
#define TIMED(clock, key, call) do { double w_ = WALL, t_ = clock; call; note2(key, clock - t_, WALL - w_); } while (0)
"""

# The stack can be followed with frame pointers, or only with .eh_frame.
FRAMES = ["-O1", "-DFRAMES", "-fno-omit-frame-pointer", "-mno-omit-leaf-frame-pointer"]
NO_FRAMES = ["-O2", "-fomit-frame-pointer"]
COMMON = ["-g", "-gdwarf-5", "-fno-optimize-sibling-calls", "-fno-toplevel-reorder", "-fcf-protection=none", "-w"]


def names(rng, count):
    found = set()
    while len(found) < count:
        found.add(f"{rng.choice(VERBS)}_{rng.choice(NOUNS)}")
    found = sorted(found)
    rng.shuffle(found)
    return found


class Builder:
    def __init__(self, tmp):
        self.tmp, self.count = tmp, 0

    def compile(self, source, flags, name="program", libs=(), prelude=True):
        self.count += 1
        folder = os.path.join(self.tmp, f"build{self.count}")
        os.mkdir(folder)
        c, out = os.path.join(folder, f"{name}.c"), os.path.join(folder, name)
        with open(c, "w") as f:
            f.write((PRELUDE if prelude else "") + source)
        flags = [f for f in COMMON if os.uname().machine == "x86_64" or "cf-protection" not in f] + list(flags)
        result = subprocess.run(["gcc", *flags, "-o", out, c, *libs, "-pthread"], capture_output=True, text=True, cwd=folder)
        if result.returncode:
            raise RuntimeError(f"the tester couldn't compile a program:\n{result.stderr}")
        return out


def leaves(functions):
    return "\n".join(f"static FN void {f}(long n) {{ WORK(n) }}" for f in functions)


def weights(rng, count):
    shares = [24, 13, 7, 4, 2][:count]
    rng.shuffle(shares)
    return shares


def flat(rng):
    """main calls four functions in turns."""
    fs = names(rng, 4)
    calls = "\n".join(f'        TIMED(CPU, "{f}", {f}({10 * w}));' for f, w in zip(fs, weights(rng, 4)))
    return leaves(fs) + f"""
int main(void) {{
    for (int round = 0; round < 9; round++) {{
{calls}
    }}
    write_truth();
    puts("finished");
    return 5;
}}"""


PHASE = "static FN void %s(double until) { u32 x = 1; while (WALL < until) for (int i = 0; i < 1000000; i++) x = STEP(x); sink += x; }\n"


def phases(rng):
    """Two functions run one after the other: 0-200 ms and 200-500 ms."""
    a, b = names(rng, 2)
    return (a, b), PHASE % a + PHASE % b + f"""
int main(int argc, char **argv) {{
    double start = WALL;
    {a}(start + 0.2);
    {b}(start + 0.5);
    puts("finished");
    return 3;
}}"""


TIMERS = r"""
static volatile sig_atomic_t ticks;
static void on_tick(int s) { ticks++; }
int main(void) {
    signal(SIGALRM, on_tick);
    struct itimerval every = {{0, 5000}, {0, 5000}};
    setitimer(ITIMER_REAL, &every, NULL);
    double end = WALL + 0.4;
    u32 x = 1;
    while (WALL < end) x = STEP(x);
    sink = x;
    printf("%s\n", ticks >= 20 ? "enough signals" : "signals are missing");
    fflush(stdout);
    raise(SIGUSR1);
}"""


def sleepy(rng):
    """Works and waits in turns."""
    a, b, wait = names(rng, 3)
    return (a, b, wait), leaves([a, b]) + f"""
static FN void {wait}(void) {{ struct timespec t = {{0, 30000000}}; nanosleep(&t, NULL); sink++; }}
int main(void) {{
    int fd = epoll_create1(0), interrupted = 0;
    for (int i = 0; i < 14; i++) {{
        TIMED(CPU, "{a}", {a}(120));
        {wait}();
        struct epoll_event e;
        if (epoll_wait(fd, &e, 1, 20) < 0) interrupted++;
        TIMED(CPU, "{b}", {b}(50));
    }}
    write_truth();
    printf("epoll_wait was interrupted %s\\n", interrupted <= 3 ? "at most 3 times" : "often");
}}"""


def threaded(rng):
    """Two threads, then many short ones, then exit while a thread still runs."""
    fs = names(rng, 4)
    works = "\n".join(
        f'static void *run_{i}(void *arg) {{ for (int i = 0; i < 10; i++) TIMED(CPU, "{f}", {f}({w})); return NULL; }}'
        for i, (f, w) in enumerate(zip(fs[:2], rng.sample([160, 380], 2))))
    return leaves(fs) + works + f"""
static void *run_short(void *arg) {{ TIMED(CPU, "{fs[2]}", {fs[2]}(5)); return NULL; }}
static void *run_forever(void *arg) {{ for (;;) {fs[3]}(1); }}
int main(void) {{
    pthread_t t[2], s;
    void *(*run[])(void *) = {{run_0, run_1}};
    for (int i = 0; i < 2; i++) pthread_create(&t[i], NULL, run[i], NULL);
    for (int i = 0; i < 2; i++) pthread_join(t[i], NULL);
    for (int i = 0; i < 150; i++) {{ pthread_create(&s, NULL, run_short, NULL); pthread_join(s, NULL); }}
    write_truth();
    puts("finished");
    fflush(stdout);
    pthread_create(&s, NULL, run_forever, NULL);
    usleep(20000);
    _exit(6);
}}"""


def nested(rng):
    """Paths through several callers, a thread, and a call that never returns."""
    a, b, c, leaf, other, root, last, finish = names(rng, 8)
    return {"roots": ["main", root]}, leaves([leaf, other]) + f"""
static FN void {c}(long n) {{ TIMED(CPU, KEY "{b};{c};{leaf}", {leaf}(n)); sink++; }}
static FN void {b}(long n) {{ {c}(n); sink++; }}
static FN void {a}(long n) {{ TIMED(CPU, KEY "{a};{leaf}", {leaf}(n)); TIMED(CPU, KEY "{a};{other}", {other}(n / 2)); sink++; }}
static FN void *{root}(void *arg) {{ for (int i = 0; i < 10; i++) TIMED(CPU, "{root};{other}", {other}(150)); sink++; return NULL; }}
static FN __attribute__((noreturn)) void {finish}(void) {{
    TIMED(CPU, KEY "{last};{finish}", WORK(2000));
    write_truth();
    puts("finished");
    exit(0);
}}
static FN __attribute__((noreturn)) void {last}(void) {{ sink++; {finish}(); }}
static FN void after_{last}(void) {{ sink++; }}
int main(void) {{
    pthread_t t;
    pthread_create(&t, NULL, {root}, NULL);
    for (int i = 0; i < 10; i++) {{ {b}(130); {a}(200); }}
    pthread_join(t, NULL);
    {last}();
}}""".replace("KEY ", '"main;" ')


def recursive(rng, depth):
    down, leaf = names(rng, 2)
    return (down, leaf), leaves([leaf]) + f"""
static FN void {down}(int n) {{ if (n > 1) {down}(n - 1); else TIMED(CPU, "leaf", {leaf}(2500)); sink++; }}
int main(void) {{ {down}({depth}); write_truth(); puts("finished"); }}"""


def frameless(rng):
    """Without frame pointers: callbacks from libc, and a frame of variable size."""
    order, sort, varying, leaf, outer, other = names(rng, 6)
    known = {"main", order, sort, varying, leaf, outer, other}
    return known, leaves([leaf, other]) + f"""
static FN int {order}(const void *a, const void *b) {{ WORK(12) return *(const int *)a - *(const int *)b; }}
static FN void {sort}(int *v, int n) {{ qsort(v, n, sizeof *v, {order}); sink++; }}
static FN void {varying}(int n) {{
    volatile char space[n];
    memset((char *)space, n, n);
    TIMED(CPU, "main;{outer};{varying};{leaf}", {leaf}(n));
    sink += space[n / 2];
}}
static FN void {outer}(int n) {{ long keep[4] = {{n, n + 1, n + 2, n + 3}}; {varying}(n); sink += keep[n % 4]; }}
int main(void) {{
    for (int i = 0; i < 10; i++) {{
        int v[32];
        for (int k = 0; k < 32; k++) v[k] = k * 7919 % 101;
        TIMED(CPU, "main;{sort};{order}", {sort}(v, 32));
        {outer}(100 + i * 5);
        TIMED(CPU, "main;{other}", {other}(60));
    }}
    write_truth();
    puts("finished");
}}"""


def hot_lines(rng):
    """One function with three loops. Its truth is by line number, filled in later."""
    f, g = names(rng, 2)
    a, b, c, d = weights(rng, 4)
    loop = "for (long i = 0; i < %d00000L; i++) x = STEP(x); // hot"
    return f"""
static FN void {f}(void) {{
    double t;
    u32 x = 1;
    t = CPU;
    {loop % (10 * a)}
    note("LINE0", CPU - t);
    sink += x;
    t = CPU;
    {loop % (10 * b)}
    note("LINE1", CPU - t);
    sink += x;
}}
static FN void {g}(void) {{
    u32 x = 1;
    double t = CPU;
    {loop % (10 * c)}
    note("LINE2", CPU - t);
    sink += x;
    t = CPU;
    {loop % (10 * d)}
    note("LINE3", CPU - t);
    sink += x;
}}
int main(void) {{
    for (int i = 0; i < 9; i++) {{ {f}(); {g}(); }}
    write_truth();
    puts("finished");
}}"""


def waiting(rng):
    """Time by the clock: work, sleep, a lock and a pipe."""
    work, nap, locked, reader, hold = names(rng, 5)
    return {"roots": ["main", "run_lock", "run_read"], "names": (work, nap, locked, reader, hold)}, leaves([work]) + f"""
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static int ends[2];
static FN void {nap}(long ms) {{ struct timespec t = {{0, ms * 1000000}}; nanosleep(&t, NULL); sink++; }}
static FN void {locked}(void) {{ pthread_mutex_lock(&lock); pthread_mutex_unlock(&lock); sink++; }}
static FN void {reader}(void) {{ char c; sink += read(ends[0], &c, 1); }}
static FN void *run_lock(void *arg) {{ TIMED(WALL, "run_lock;{locked};[futex]", {locked}()); TIMED(WALL, "run_lock;{work}", {work}(1200)); sink++; return NULL; }}
static FN void *run_read(void *arg) {{ TIMED(WALL, "run_read;{reader};[read]", {reader}()); TIMED(WALL, "run_read;{nap};[sleep]", {nap}(250)); sink++; return NULL; }}
int main(void) {{
    pthread_t a, b;
    if (pipe(ends)) return 1;
    pthread_mutex_lock(&lock);
    pthread_create(&a, NULL, run_lock, NULL);
    pthread_create(&b, NULL, run_read, NULL);
    for (int i = 0; i < 5; i++) {{
        TIMED(WALL, "main;{nap};[sleep]", {nap}(70));
        TIMED(WALL, "main;{work}", {work}(400));
    }}
    pthread_mutex_unlock(&lock);
    if (write(ends[1], "x", 1) != 1) return 1;
    TIMED(WALL, "main;{nap};[sleep]", {nap}(300));
    pthread_join(a, NULL);
    pthread_join(b, NULL);
    write_truth();
    puts("finished");
}}"""


def varied(rng, count=40):
    """Many different functions, to read from the file and not to run."""
    fs = names(rng, count)
    out = ["#include <stdio.h>\n#include <string.h>\n#include <stdlib.h>\nstatic volatile int sink;\n"]
    for i, f in enumerate(fs):
        static = rng.choice(["static ", ""]) + "__attribute__((noipa, used)) "
        kind = rng.randrange(5)
        if kind == 0:
            out.append(f"{static}int {f}(int n) {{\n    int s = n;\n    for (int i = 0; i < n; i++)\n        s = s * 31 + i;\n    return s;\n}}\n")
        elif kind == 1:
            callee = fs[rng.randrange(i)] if i else "abs"
            decl = "" if i else ""
            out.append(f"{static}int {f}(int n) {{{decl}\n    char text[{rng.randrange(32, 400)}];\n    snprintf(text, sizeof text, \"%d\", n);\n    if (n > 3)\n        sink = {callee}(n - 1);\n    return strlen(text);\n}}\n")
        elif kind == 2:
            out.append(f"{static}int {f}(int n) {{\n    char text[n + 1];\n    memset(text, n, n);\n    sink = puts(text);\n    return text[n / 2];\n}}\n")
        elif kind == 3:
            out.append(f"{static}int {f}(int n) {{\n    if (n < 0)\n        abort();\n    int a = atoi(getenv(\"A\")), b = atoi(getenv(\"B\"));\n    int c = atoi(getenv(\"C\"));\n    return a * n + b - c;\n}}\n")
        else:
            out.append(f"{static}int {f}(int n) {{\n    switch (n) {{\n    case 1: return sink;\n    case 2: return puts(\"two\");\n    case 3: sink = 4; break;\n    case 9: return rand();\n    }}\n\n\n    return n * {rng.randrange(3, 99)};\n}}\n")
    out.append("int main(void) { return 0; }\n")
    return "\n".join(out)
