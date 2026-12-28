#include "profiler.h"

#include <elf.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/user.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static struct {
    struct process process;
    struct thread {
        pid_t tid;
        long syscall; // the last one it waited in
    } *threads;
    size_t thread_count;
    bool finished;
    int status;
} target;

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

static void forget_thread(pid_t tid) {
    for (size_t i = 0; i < target.thread_count; i++)
        if (target.threads[i].tid == tid)
            target.threads[i] = target.threads[--target.thread_count];
}

static struct thread *thread_of(pid_t tid) {
    for (size_t i = 0; i < target.thread_count; i++)
        if (target.threads[i].tid == tid)
            return &target.threads[i];
    return NULL;
}

static void remember_thread(pid_t tid) {
    if (thread_of(tid))
        return;
    target.threads = grow(target.threads, target.thread_count, sizeof *target.threads);
    target.threads[target.thread_count++] = (struct thread){tid, -1};
}

// Handles anything that happened to a thread, and lets it continue. Returns
// true if it stopped because of PTRACE_INTERRUPT: then it stays stopped.
static bool handle(pid_t tid, int status, bool interrupted) {
    if (WIFEXITED(status) || WIFSIGNALED(status)) {
        forget_thread(tid);
        if (tid == target.process.pid) {
            target.finished = true;
            target.status = status;
        }
        return false;
    }
    int event = status >> 16, sig = WSTOPSIG(status);
    if (event == PTRACE_EVENT_STOP) {
        if (sig == SIGTRAP) {
            if (interrupted)
                return true;
            remember_thread(tid); // a new thread starts like this
            ptrace(PTRACE_CONT, tid, 0, 0);
        } else {
            ptrace(PTRACE_LISTEN, tid, 0, 0); // stopped by SIGSTOP or Ctrl-Z, until SIGCONT
        }
    } else if (event) {
        ptrace(PTRACE_CONT, tid, 0, 0); // it created a thread
    } else {
        ptrace(PTRACE_CONT, tid, 0, (long)sig); // it gets a signal: pass it on
    }
    return false;
}

static void handle_all(void) {
    int status;
    pid_t tid;
    while (!target.finished && (tid = waitpid(-1, &status, __WALL | WNOHANG)) > 0)
        handle(tid, status, false);
}

// The state of a thread: R(unning), S(leeping), ...
static char thread_state(pid_t tid) {
    char path[64], text[512];
    snprintf(path, sizeof path, "/proc/%d/task/%d/stat", target.process.pid, tid);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return 0;
    ssize_t n = read(fd, text, sizeof text - 1);
    close(fd);
    text[n > 0 ? n : 0] = 0;
    char *name_end = strrchr(text, ')'); // the name can contain anything
    return name_end && name_end[1] ? name_end[2] : 0;
}

// The system call that a thread waits in.
static long current_syscall(struct thread *t) {
    char path[64];
    long nr = -1;
    if (!t)
        return nr;
    snprintf(path, sizeof path, "/proc/%d/task/%d/syscall", target.process.pid, t->tid);
    FILE *f = fopen(path, "re");
    if (f) {
        if (fscanf(f, "%ld", &nr) != 1)
            nr = -1;
        fclose(f);
    }
    // After an interruption, the kernel continues some calls (such as nanosleep)
    // with this one. It's still the same call for the program.
    if (nr == SYS_restart_syscall)
        return t->syscall;
    if (nr >= 0) // -1: in the program's own code
        t->syscall = nr;
    return nr;
}

static bool read_registers(pid_t tid, struct registers *r) {
    struct user_regs_struct u;
    struct iovec io = {&u, sizeof u};
    if (ptrace(PTRACE_GETREGSET, tid, (void *)NT_PRSTATUS, &io) < 0)
        return false;
#if defined(__x86_64__)
    *r = (struct registers){u.rip, u.rsp, u.rbp, 0};
#elif defined(__aarch64__)
    *r = (struct registers){u.pc, u.sp, u.regs[29], u.regs[30]};
#endif
    return true;
}

static void sample_thread(struct thread *thread, const struct tracer *t) {
    pid_t tid = thread->tid; // the array can change while we wait
    static struct frame frames[MAX_FRAMES];
    // Don't disturb a thread that waits: some system calls would fail with EINTR.
    char state = thread_state(tid);
    if (state != 'R' && !t->wall && !t->once)
        return;
    if (!state || state == 'Z' || state == 'X') // it ended
        return;
    long syscall = state == 'R' ? -1 : current_syscall(thread);
    if (ptrace(PTRACE_INTERRUPT, tid, 0, 0) < 0)
        return;
    // Wait for any thread, not just this one. If the process is exiting, its main
    // thread only ends after we've been told about the end of all others.
    int status;
    for (pid_t who; !target.finished && (who = waitpid(-1, &status, __WALL)) > 0;) {
        bool stopped = handle(who, status, who == tid);
        if (who != tid)
            continue;
        // If it stopped for another reason, handle() let it continue. That stop
        // also cancelled the interruption, so don't wait for a second one.
        if (stopped) {
            // It may have started to wait after we read its state. Remember the call:
            // the next time we look, it could be restart_syscall already.
            if (t->wall && state == 'R')
                current_syscall(thread_of(tid));
            struct registers regs;
            if (read_registers(tid, &regs))
                t->sample(frames, unwind(&target.process, regs, frames, t->max_frames), syscall);
            ptrace(PTRACE_CONT, tid, 0, 0);
        }
        return;
    }
}

// The child waits until we're attached, before it turns into the program.
static bool start(char **command) {
    int go[2], failed[2];
    if (pipe2(go, O_CLOEXEC) || pipe2(failed, O_CLOEXEC))
        return false;
    sigset_t before, chld;
    sigemptyset(&chld);
    sigaddset(&chld, SIGCHLD);
    sigprocmask(SIG_BLOCK, &chld, &before); // for sigtimedwait
    pid_t pid = fork();
    if (pid == 0) {
        char c;
        close(go[1]);
        sigprocmask(SIG_SETMASK, &before, NULL);
        if (read(go[0], &c, 1) == 1)
            execvp(command[0], command);
        int error = errno;
        if (write(failed[1], &error, sizeof error) < 0)
            _exit(1);
        _exit(127);
    }
    close(go[0]), close(failed[1]);
    target.process.pid = pid;
    remember_thread(pid);
    if (pid < 0 || ptrace(PTRACE_SEIZE, pid, 0, PTRACE_O_TRACECLONE | PTRACE_O_EXITKILL) < 0) {
        perror("can't trace the program");
        close(go[1]);
        return false;
    }
    int error;
    bool started = write(go[1], "x", 1) == 1 && read(failed[0], &error, sizeof error) == 0;
    if (!started)
        fprintf(stderr, "%s: %s\n", command[0], strerror(error));
    close(go[1]), close(failed[0]);
    return started;
}

int run_traced(char **command, const struct tracer *t) {
    if (!start(command))
        return 127;
    sigset_t chld;
    sigemptyset(&chld);
    sigaddset(&chld, SIGCHLD);
    srand48(time(NULL) ^ getpid());
    double next = now() + t->first;
    bool done = false;
    for (;;) {
        handle_all();
        if (target.finished)
            break;
        double wait = done ? 1 : next - now();
        if (wait > 0) {
            // Wakes up early when something happens to a thread.
            struct timespec timeout = {(time_t)wait, (long)((wait - (time_t)wait) * 1e9)};
            sigtimedwait(&chld, NULL, &timeout);
            continue;
        }
        if (t->once) {
            sample_thread(&target.threads[0], t);
            done = true;
            continue;
        }
        for (size_t i = target.thread_count; i-- > 0 && !target.finished;)
            if (i < target.thread_count)
                sample_thread(&target.threads[i], t);
        // Between half and one and a half intervals. A program that repeats something
        // in step with a regular timer would always be sampled at the same place.
        double pause = t->interval * (0.5 + drand48());
        next += pause;
        if (next < now())
            next = now() + pause; // too slow: skip samples, instead of taking many at once
    }
    int status = target.status;
    return WIFSIGNALED(status) ? 128 + WTERMSIG(status) : WEXITSTATUS(status);
}
