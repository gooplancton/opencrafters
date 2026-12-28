In this stage, you'll put the last two parts together, and show the lines that take the most time.

### The command

`hot` works like `top`, but counts lines instead of functions:

```bash
$ ./your_program.sh hot -o profile.txt -- ./program
$ cat profile.txt
samples: 498
45.2% 225 work.c:17
31.5% 157 work.c:23
23.3% 116 work.c:41
```

Count samples without a known line as `??:0`.

### Reading such a profile

In a long function, this shows you which loop matters. But be careful when you look at single lines:

- The compiler moves instructions, merges lines, and removes others. A line can look expensive because of its neighbor.
- The CPU works on hundreds of instructions at once. When it stops, it shows the oldest one that isn't finished. This is often the one that **waits** for a slow one, and not the slow one itself. A division or a load from memory shows up a line too late. This is called **skid**.

### Tests

The tester will profile a program with two functions and four loops, each on a line of its own. The result may be wrong by at most 10 percentage points.

### Notes

- The program is compiled with `-g`. Without it, there's no line table.
