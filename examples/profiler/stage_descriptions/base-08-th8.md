In this stage, you'll sample all threads of a program.

### Threads and ptrace

For `ptrace`, every thread is separate. You attach to each one, stop each one, and get events from each one. All these functions take the **thread ID**. The main thread's ID is the process ID.

With the option `PTRACE_O_TRACECLONE`, you're attached to new threads automatically. Two things happen when a thread creates another one:

- The creating thread stops, with `status >> 16` equal to `PTRACE_EVENT_CLONE` (3).
- The new thread starts with a stop, which looks like the one after `PTRACE_INTERRUPT`.

They can arrive in any order. If `waitpid` returns a thread that you don't know, add it to your list. Let both continue.

`waitpid(-1, &status, __WALL)` returns events of all threads. The state of a thread is in `/proc/<pid>/task/<tid>/stat`.

### Things that go wrong

Until now, only one thread could cause events. Now a lot can happen between your request to stop a thread and its answer:

- **You ask a thread to stop, and it stops for another reason first**, for example because it creates a thread. This stop counts as the answer, and the kernel forgets your request. If you keep waiting for the "right" stop, you wait until something else happens. Let the thread continue, and skip this sample.
- **You wait only for the thread you've asked, and the process is exiting.** The kernel reports the end of the main thread only after you've picked up the end of all others. If you wait for the main thread alone, nothing ever happens again. Always wait for `-1`, and handle events of other threads as they come.

### Tests

The tester will run a program that starts two long threads, and then 150 short ones, one after the other. Your profile must match the CPU time of all threads together. In the end, the program calls `_exit` while another thread is still running.

### Notes

- Handle events quickly. Each new thread stands still until you let it continue.
- Threads are gone at any time. If a `ptrace` call or reading a file fails, skip the thread. You'll get an event for its end.
