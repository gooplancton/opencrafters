In this stage, you'll take samples only when the program uses the CPU.

### The problem

A server waits most of the time. If you sample it every 2 ms, 95% of the samples show a system call that waits for a request. That's not what you want to know when you look for slow code.

There's another problem. If a process waits in a system call, `PTRACE_INTERRUPT` wakes it up. The kernel continues most calls as if nothing had happened, but some return the error `EINTR` ("interrupted system call"), for example `epoll_wait`. Not every program handles this. A profiler shouldn't change what a program does.

### The state of a process

`/proc/<pid>/stat` has one line with many fields:

```
1234 (my program) R 1200 1234 ...
```

The third field is the state: `R` is running (or ready to run), `S` is waiting. There are a few others, such as `Z` for a process that has ended.

The second field is the name, and it can contain spaces and parentheses. Look for the **last** `)` in the line. The state comes after it.

Read the state before each sample, and only stop the process if it's `R`.

### Tests

The tester will run a program that works, sleeps, and calls `epoll_wait` in turns:

- The shares of your profile must match its **CPU time**.
- `epoll_wait` may fail with `EINTR` at most 3 times. You can't avoid it completely, since the process can start to wait after you've read its state.

### Notes

- `snapshot` should still work if the program waits.
