In this stage, you'll find the function that an address belongs to.

### The command

`resolve` reads addresses from stdin, one per line in hexadecimal. For each, it prints the name of the function, and the distance from its start:

```bash
$ printf '0x401136\n0x401140\n0x10\n' | ./your_program.sh resolve ./program
parse_header+0x0
parse_header+0xa
??
```

### Rules

- Take the function with the largest start that isn't after the address.
- If the address is past the end of this function (start + size), print `??`. There can be padding between functions, and code without a symbol.
- Ignore functions with size 0.
- Several symbols can have the same address: the C library has many functions with two or more names. Take a global one if there is one, and among those the first in alphabetical order.

### Finding it quickly

A profiler resolves many addresses, and large programs have a lot of functions. Chrome has more than 500,000. The list is already sorted, so use a **binary search**: 16 steps are enough for 50,000 functions.

### Tests

The tester will ask for random addresses in a program and in a library, many of them right at the start or the end of a function. Then it will ask for 400,000 addresses in a program with 50,000 functions, which may take at most 3 seconds.

### Notes

- Addresses can be anything up to 2<sup>64</sup> - 1.
- When you write many lines, make sure that your output is buffered.
