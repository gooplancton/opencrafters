In this stage, you'll take samples as long as the program runs. This makes it a profiler.

### Sampling

Stop the program every **2 milliseconds**, note the function it's in, and let it continue. In the end, count how often you saw each function.

This isn't exact, but the error is small and you can estimate it. If a function takes 50% of the time and you have 1,000 samples, your result will usually be between 47% and 53%. With four times as many samples, the error is half as large. The alternative is to measure every call. That's exact, but it can make a program many times slower, and it slows down small functions the most. The profile then shows the cost of profiling.

### Don't sample in step

If you take a sample exactly every 2 ms, and the program does the same thing every 2 ms, you always see the same part of it. Make each pause a bit different, for example a random time between 1 and 3 ms. `perf` users often choose 99 samples per second instead of 100 for the same reason.

### The command

```bash
$ ./your_program.sh top -o profile.txt -- ./program
$ cat profile.txt
samples: 512
61.3% 314 parse_header
38.3% 196 hash_block
0.4% 2 ??
```

The first line has the number of samples. Then there's a line for each function with its share, its number of samples, and its name. The most frequent one comes first, and functions with the same number are sorted by name.

### Tests

The tester will run a program with four functions that take different shares of the time. The program measures the shares itself, and your profile may be wrong by at most **10 percentage points**. You need at least 100 samples per second.

Then it will run a program that gets 200 signals per second, and must receive them.

### Notes

- When you're late for a sample, skip it. Don't take several at once to catch up: they'd all show the same place.
- Resolve the functions while the program still exists. You can't read the `maps` file of a process that has ended.
- If the machine is busy, results get worse. The tester tries a second time before it fails.
