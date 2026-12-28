#ifndef DEBUG_H
#define DEBUG_H

// Like fprintf(stderr, ...), but safe to use inside an allocator: printf may
// call malloc, and then you'd be calling yourself. This only uses the stack.
__attribute__((format(printf, 1, 2))) void debug_log(const char *format, ...);

#endif
