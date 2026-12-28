In this stage, you'll summarize call stacks by function.

### Self and total

There are two ways to count the samples of a function:

- **Self**: it was running itself. It's the last function in the stack.
- **Total**: it was running, or something it called. It's anywhere in the stack.

A function with much self time has slow code. A function with much total time and little self time delegates its work, and may do so too often. `main` has nearly 100% total time, and that means nothing.

### Recursion

If a function calls itself, it's in a stack several times. Count the stack only **once** for its total. Otherwise it could have more than 100%.

### The command

`report` reads a file in the folded format and prints a table. Sort by total, then by self (both from large to small), then by name.

```bash
$ cat profile.txt
main;draw 40
main;parse 10
main;parse;parse;read 20
main;parse;read 30
$ ./your_program.sh report profile.txt
self total function
0 100 main
10 60 parse
50 50 read
40 40 draw
```

### Tests

The tester will use this example and a random profile with recursion.

### Notes

- Names can contain spaces: in C++, `operator new` and `push_back(int const&)` are normal. The number starts after the **last** space in the line.
- The lines can have any order.
