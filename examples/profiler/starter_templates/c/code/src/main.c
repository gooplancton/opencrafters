#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

// Starts a program. If there's none with this name, the child exits with 127, like in a shell.
static pid_t start(char **command) {
    pid_t pid = fork();
    if (pid == 0) {
        execvp(command[0], command);
        fprintf(stderr, "%s: %s\n", command[0], strerror(errno));
        _exit(127);
    }
    return pid;
}

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

static double seconds(struct timeval t) { return t.tv_sec + t.tv_usec / 1e6; }

static int stat_command(const char *output, char **command) {
    double begin = now();
    pid_t pid = start(command);
    int status;
    struct rusage usage;
    if (pid < 0 || wait4(pid, &status, 0, &usage) < 0)
        return 1;
    double wall = now() - begin;

    // Uncomment the code below to pass the first stage
    // FILE *f = fopen(output, "w");
    // if (!f)
    //     return 1;
    // fprintf(f, "wall: %.3f\n", wall);
    // fprintf(f, "user: %.3f\n", seconds(usage.ru_utime));
    // fprintf(f, "sys: %.3f\n", seconds(usage.ru_stime));
    // if (WIFSIGNALED(status))
    //     fprintf(f, "signal: %d\n", WTERMSIG(status));
    // else
    //     fprintf(f, "exit: %d\n", WEXITSTATUS(status));
    // fclose(f);

    // End like the program did.
    return WIFSIGNALED(status) ? 128 + WTERMSIG(status) : WEXITSTATUS(status);
}

int main(int argc, char **argv) {
    // You can use print statements as follows for debugging, they'll be visible when running tests.
    fprintf(stderr, "Logs from your program will appear here!\n");

    // stat -o <file> -- <command> [arguments...]
    if (argc >= 6 && !strcmp(argv[1], "stat") && !strcmp(argv[2], "-o") && !strcmp(argv[4], "--"))
        return stat_command(argv[3], argv + 5);
    fprintf(stderr, "Usage: %s stat -o <file> -- <command> [arguments...]\n", argv[0]);
    return 1;
}
