In this stage, you'll run your hot thread with **real-time scheduling**.

### SCHED_FIFO

Linux's default scheduler (`SCHED_OTHER`) shares CPUs fairly: any other runnable task on your CPU gets a turn, and your thread waits. A `SCHED_FIFO` thread is different: it runs until it blocks or yields, and preempts every normal task. Busy polling, a `SCHED_FIFO` thread never gives its CPU away.

```rust
let param = libc::sched_param { sched_priority: priority };
unsafe { libc::sched_setscheduler(0, libc::SCHED_FIFO, &param) };
```

This is powerful and dangerous: a spinning real-time thread can starve everything else on its CPU, including kernel work. That's why you pinned it to a dedicated CPU first. Linux also keeps 5% of each second for normal tasks by default (`/proc/sys/kernel/sched_rt_runtime_us`).

### Permissions

Real-time scheduling needs the `CAP_SYS_NICE` capability (or a raised `ulimit -r`). OpenCrafters runs this course's tests in Docker with `--cap-add SYS_NICE`. If the tester reports that the environment doesn't allow real-time scheduling, check that your Docker host uses cgroup v2 (Colima and Docker Desktop do).

### Tests

The tester passes `--cpu <n> --rt-priority <p>` and checks that your busiest thread uses `SCHED_FIFO` with priority `p`.
