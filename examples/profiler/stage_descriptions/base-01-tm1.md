Welcome to the profiler challenge! You'll build a **sampling profiler**. It stops a program hundreds of times per second, looks at what it's doing, and lets it continue. If a function shows up in 60% of the samples, it takes about 60% of the time. This works on any program, without changing it, and slows it down very little. `perf`, `samply`, `py-spy` and many others work like this.

In this stage, you'll start with the simplest question: how long does a program take?

### Two kinds of time

- **Wall time** is what a clock on the wall shows between start and end.
- **CPU time** is how long the program was running on a CPU. It's divided into **user** time, in the program's own code, and **system** time, in the kernel.

If a program needs 2 seconds and only 0.1 seconds of CPU time, it waits: for the disk, the network, or another program. Making its code faster won't help. With several threads, CPU time can also be larger than wall time.

### Running a program

On Linux, a process starts another one in two steps. `fork` creates a copy of itself, and the copy turns into the other program with `execvp`. The parent then calls `wait4`, which waits for the end, and returns the **status** and the **resource usage** of the child: `ru_utime` is the user time and `ru_stime` the system time.

### The command

```bash
$ ./your_program.sh stat -o stat.txt -- sleep 0.25
$ cat stat.txt
wall: 0.251
user: 0.001
sys: 0.000
exit: 0
```

All times are in seconds, with 3 digits after the point. Your results go to the file given with `-o`, because stdout belongs to the program. Everything after `--` is the program and its arguments, even if it looks like an option.

The program must work as if your profiler wasn't there:

- It gets your stdin, stdout and stderr.
- Your exit code is the program's exit code.
- If a signal ends the program, the last line is `signal: <number>` instead of `exit: <code>`, and your exit code is 128 plus the number, like in a shell.
- If the program can't be started, print an error to stderr and exit with code 127.

### Tests

The tester will run:

- a program that works and sleeps. Wall time may be wrong by 0.1 seconds, and CPU time by 0.05.
- `sh -c 'exit 42'` with random exit codes, and a shell that ends itself with a signal,
- `printf` with arguments that have spaces or are empty, and `cat` with some input,
- a program that doesn't exist.

### Notes

- To pass this stage, uncomment the code in the starter repository.
