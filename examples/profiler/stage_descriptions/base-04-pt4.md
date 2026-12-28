In this stage, you'll stop a program while it runs, and see where it is.

### ptrace

`ptrace` lets a process control another one. Debuggers use it. You need these requests:

| Request             | Meaning                                                               |
|---------------------|-----------------------------------------------------------------------|
| `PTRACE_SEIZE`      | attach to a process, without stopping it                              |
| `PTRACE_INTERRUPT`  | ask it to stop                                                        |
| `PTRACE_GETREGSET`  | read the registers of a stopped process                               |
| `PTRACE_CONT`       | let it continue, and give it a signal if the last argument isn't 0    |

A stop is reported by `waitpid`, like the end of a process. `WIFSTOPPED(status)` tells you that it's only a stop.

### Attaching from the start

You want to attach before the program runs its first instruction. A pipe helps: the child waits for a byte from the pipe before it calls `execvp`. The parent attaches first, and then writes the byte.

Use the option `PTRACE_O_EXITKILL` with `PTRACE_SEIZE`. Then the program ends if your profiler crashes, and doesn't stay stopped forever.

### Kinds of stops

A traced process also stops for other reasons than your request. Each time, it stands still until you call `PTRACE_CONT`:

- `status >> 16` is `PTRACE_EVENT_STOP` (128) and the signal is `SIGTRAP`: this is the stop you asked for.
- `status >> 16` is 0: the program is about to get a **signal**, `WSTOPSIG(status)`. Pass it on as the last argument of `PTRACE_CONT`. If you forget this, the signal is lost, and programs with timers or Ctrl-C handlers don't work.
- `PTRACE_EVENT_STOP` with another signal, such as `SIGSTOP`: someone stopped the program, for example with Ctrl-Z. Use `PTRACE_LISTEN` instead of `PTRACE_CONT`, so that it waits for `SIGCONT`.

### The program counter

`PTRACE_GETREGSET` with `NT_PRSTATUS` (1) fills a `struct user_regs_struct`{{#language_is_rust}}, which is in the `libc` crate{{/language_is_rust}}. The address of the next instruction is `rip` on x86-64, and `pc` on arm64.

### The command

`snapshot` runs a program, stops it once after some milliseconds, and writes the name of the function that its main thread is in. Then the program continues until it ends.

```bash
$ ./your_program.sh snapshot -o snapshot.txt --after 100 -- ./program
$ cat snapshot.txt
function: parse_header
```

If the program has ended before, write `function: none`. Output and exit codes work as in the `stat` command.

### Tests

The tester will run a program that spends its first 200 ms in one function, and then 300 ms in another. It will also run a program that needs its signals, and one that ends before you can stop it.

The programs are compiled with `-no-pie`, so that the addresses in memory are the same as in the file. The next stage handles the others.

### Notes

- Don't wait with `sleep` until it's time for the sample: the program may stop for a signal in the meantime, and would have to wait for you. Block the signal `SIGCHLD` with `sigprocmask`, and call `sigtimedwait` for it. It returns when something happens to the child, or when the time is up. Unblock the signal in the child, before `execvp`.
- `waitpid` with `WNOHANG` returns at once if there's nothing new. One `SIGCHLD` can stand for several events, so call it until it has nothing left.
- Pass `__WALL` to `waitpid`. You'll need it for threads later.
