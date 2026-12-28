In this last stage, you'll find out why the CPU doesn't go faster.

### Beyond functions

Your profiler says that 60% of the time is spent in one loop. The loop looks fine. Now what? It may wait for memory, mispredict its branches, or simply have a lot to do. Each case needs a different solution.

CPUs have **performance counters**, which count events such as cycles, instructions and cache misses. On Linux, `perf stat` reads them. There are hundreds of events, and it's easy to get lost. A CPU can hide a cache miss completely if it finds other work in the meantime.

### Top-down analysis

Ahmad Yasin's **top-down method**, published at Intel in 2014, starts from the other end. A CPU that can start 4 operations (*µops*) per cycle has 4 **slots** in each cycle. Every slot is used in one of four ways:

| Category            | What happened to the slot                                           | What helps                                 |
|---------------------|---------------------------------------------------------------------|--------------------------------------------|
| **Retiring**        | it did useful work                                                  | do less, or use SIMD                       |
| **Bad speculation** | the work was thrown away after a mispredicted branch                | fewer or more predictable branches         |
| **Frontend bound**  | the CPU couldn't load instructions fast enough                      | smaller code, better code layout           |
| **Backend bound**   | the work had to wait for data, or for a free execution unit         | better memory layout, prefetching, shorter dependency chains |

The largest category tells you where to look. Only then do you look at more detailed counters.

### The formulas

With `slots = 4 * cycles`:

- retiring = `uops_retired.retire_slots` / slots
- bad speculation = (`uops_issued.any` - `uops_retired.retire_slots` + 4 * `int_misc.recovery_cycles`) / slots
- frontend bound = `idq_uops_not_delivered.core` / slots
- backend bound = 1 - the three others

These are the events of Intel's Skylake CPUs. Other CPUs have other names, but the idea is the same.

**IPC** is `instructions / cycles`, the number of instructions per cycle.

### The command

`topdown` reads the output of `perf stat -x,`. It has one line per event, with the value first and the name third:

```
# started on Mon Dec 28 10:00:00 2026

4000000,,cycles:u,1000000,100.00,,
2440000,,instructions:u,1000000,100.00,,
```

- Ignore comments, empty lines, and events you don't need.
- Event names can have a suffix after a colon. Ignore it.
- `perf` writes `<not counted>` or `<not supported>` if there's no value. If a value that you need is missing, print the event's name to stderr, and exit with code 1.

```bash
$ ./your_program.sh topdown counters.csv
ipc: 0.61
retiring: 16.2%
bad speculation: 2.9%
frontend bound: 7.4%
backend bound: 73.5%
verdict: backend bound
```

The verdict is the largest category.

### Tests

The tester will use four files with a different verdict each, and one with an event that wasn't counted.

### Notes

- Why a file, and not your own counters? They're usually not available in containers and virtual machines. If you have a real Linux machine, try `perf stat --topdown` or `perf stat -M TopdownL1` with your own programs.
- To read counters yourself, look at `perf_event_open`. It can also stop a program after every million cache misses, so that you get a profile of the misses and not of the time.

Congratulations! You can now tell where a program spends its time, down to the line, what it waits for, and what holds back the CPU. Try your profiler on a program that you think you know well. Most people are surprised.
