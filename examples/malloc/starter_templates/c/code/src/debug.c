#include "debug.h"

#include <stdarg.h>
#include <stdio.h>
#include <unistd.h>

void debug_log(const char *format, ...) {
    char line[512];
    va_list args;
    va_start(args, format);
    int n = vsnprintf(line, sizeof line - 1, format, args);
    va_end(args);
    if (n < 0)
        return;
    if (n > (int)sizeof line - 2)
        n = sizeof line - 2;
    line[n++] = '\n';
    ssize_t written = write(2, line, n);
    (void)written;
}
