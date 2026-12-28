In this stage, you'll run your hot thread with **real-time scheduling**.

### SCHED_FIFO

Linux's default scheduler (`SCHED_OTHER`) shares CPUs fairly: any other runnable task on your CPU gets a turn, and your thread waits. A `SCHED_FIFO` thread is different: it runs until it blocks or yields, and preempts every normal task. Busy polling, a `SCHED_FIFO` thread never gives its CPU away.

You switch a thread's policy with `sched_setscheduler`. Its arguments are:

- `pid`: the ID of the thread. As before, 0 means the calling thread.
- `policy`: the new policy, a constant of the `libc` crate.
- `param`: a pointer to a `sched_param` struct, which holds the priority. For `SCHED_FIFO` it goes from 1 to 99. If several real-time threads want the same CPU, the one with the higher priority runs.

Like `sched_setaffinity`, it returns -1 if it fails.

This is powerful and dangerous: a spinning real-time thread can starve everything else on its CPU, including kernel work. That's why you pinned it to a dedicated CPU first. Linux also keeps 5% of each second for normal tasks by default (`/proc/sys/kernel/sched_rt_runtime_us`).

### Permissions

Real-time scheduling needs the `CAP_SYS_NICE` capability (or a raised `ulimit -r`). In Docker, OpenCrafters adds it with `--cap-add SYS_NICE`. If tests run directly on your Linux machine, allow it for your user in `/etc/security/limits.conf` with the line `<user> - rtprio 99`, and log in again. You can also set `OPENCRAFTERS_RUNNER=docker`. If the tester reports in Docker that the environment doesn't allow real-time scheduling, check that your Docker host uses cgroup v2 (Colima and Docker Desktop do).

### Tests

The tester passes `--cpu <n> --rt-priority <p>` and checks that your busiest thread uses `SCHED_FIFO` with priority `p`.
