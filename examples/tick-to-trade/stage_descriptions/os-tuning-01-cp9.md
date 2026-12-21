Welcome to OS tuning! Your engine now spins on a CPU. In this extension, you'll make Linux treat that CPU as yours. First step: **pin** your hot thread to it.

### CPU affinity

By default the scheduler moves threads between CPUs to balance load. Each move costs you: the thread lands on a CPU whose caches (L1, L2) don't hold its data, and the first few microseconds there are slow. Pinning keeps the thread on one CPU, where its data stays hot.

On Linux, `sched_setaffinity` restricts a thread to a set of CPUs:

```rust
let mut set: libc::cpu_set_t = unsafe { std::mem::zeroed() };
unsafe { libc::CPU_SET(cpu, &mut set) };
unsafe { libc::sched_setaffinity(0, std::mem::size_of::<libc::cpu_set_t>(), &set) }; // 0 = this thread
```

Production systems go further: the `isolcpus` kernel parameter and IRQ affinity keep every other task and interrupt off the trading cores. Those need control over the kernel's boot parameters, so they're out of scope here.

### Tests

The tester passes `--cpu <n>`. Pin your hot thread (the one that busy polls) to that CPU. The tester finds your busiest thread in `/proc/<pid>/task` and checks its `Cpus_allowed_list`.

### Notes

- Without `--cpu`, don't pin: earlier stages don't pass it.
- These stages need at least 2 CPUs. With Colima, give the VM some: `colima start --cpu 4`.
