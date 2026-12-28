In this stage, you'll find out what a program waits for.

### Off-CPU time

If a program takes 2 seconds and uses 0.1 seconds of CPU time, your profile shows you those 0.1 seconds. The other 1.9 are missing, because you skip threads that wait. A lock that everyone wants, a slow disk or a database: they're all invisible.

A **wall-clock profile** treats all threads the same. Every thread gets a sample each time, whether it runs or waits.

### What it waits for

A thread that waits is in a system call. `/proc/<pid>/task/<tid>/syscall` has its number as the first word:

```
202 0x7f3b1c000d50 0x80 0x0 ...
```

The numbers depend on the CPU's architecture, and have names in {{#language_is_c}}`<sys/syscall.h>`{{/language_is_c}}{{#language_is_rust}}the `libc` crate{{/language_is_rust}}, such as `SYS_futex`. Read the file **before** you stop the thread: afterwards it isn't waiting anymore.

Some useful ones:

| Call                             | The thread waits for                                    |
|----------------------------------|---------------------------------------------------------|
| `futex`                          | a lock, a condition variable, or the end of a thread    |
| `nanosleep`, `clock_nanosleep`   | time to pass                                            |
| `read`, `recvfrom`               | data                                                    |
| `epoll_wait`, `poll`             | any of several events                                   |

### restart_syscall

There's a trap. When you interrupt a thread that sleeps, the kernel has to continue the call afterwards. But it can't start again from the beginning, or the thread would sleep too long. So it uses a special call, `restart_syscall`, which continues with the remaining time. From your second sample on, you'd see only that. When you see it, use the last other system call of this thread.

A thread can also fall asleep between the moment you read its state and the moment it stops. Then you'd never see the original call. The file still has it while the thread is stopped, so if a thread was running, read the file once more before you let it continue. The number is -1 if the thread isn't in a system call.

### The command

`stacks --wall` adds the name of the system call in square brackets, as the last function, if the thread waits:

```bash
$ ./your_program.sh stacks --wall -o profile.txt -- ./program
$ cat profile.txt
main;compute 120
main;load;read_file;[read] 310
worker;take_job;[futex] 402
```

For calls whose name you don't know, print `[syscall_<number>]`.

### Tests

The tester will profile a program with three threads that work, sleep, wait for a lock, and read from a pipe. It compares each thread's stacks with the time that the program measured. There may be other functions between the program's own and the system call.

### Notes

- Now you do interrupt waiting threads, and some calls may fail with `EINTR`. The alternative is to remember the stack: while a thread waits, it can't change. `voluntary_ctxt_switches` in `/proc/<pid>/task/<tid>/status` tells you if the thread has been running in between.
- The program is compiled with frame pointers, but the C library may not be. If you can't get through its functions, do the extension about unwinding first.
- A thread that waits for work isn't a problem. In a wall-clock profile, look at the threads that someone is waiting for.
