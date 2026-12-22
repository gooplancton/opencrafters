In this stage, you'll collect the bytes that are stored in the symbol. The standard calls them **codewords**.

### The path through the symbol

The bits are placed in columns that are **two modules wide**, starting in the bottom right corner. The first column pair goes up, the next one goes down, and so on. In each row, the right module comes first. The numbers show the order in which you read the modules:

```
going up        going down
  7 6              1 0
  5 4              3 2
  3 2              5 4
  1 0 <- first     7 6
```

- **Skip** every module that belongs to a function pattern, and continue with the next one. A codeword can continue on the other side of a pattern, or in the next column pair.
- The vertical timing pattern (column 6) is skipped **as a whole**. The column pairs to the right of it are (20,19), (18,17) ... (8,7), and the ones to the left are (5,4), (3,2) and (1,0).

Each group of 8 bits is a codeword, with the most significant bit first. A version 1 symbol has 208 data modules, so it has 26 codewords.

### Tests

The tester will run your program with the `codewords` command:

```bash
$ ./your_program.sh codewords image.pgm
40 a4 86 56 c6 c6 f2 c2 05 15 22 10 ec 11 ec 11
5f 3d 86 6e 7e 81 d4 6a 21 cc
```

Print all codewords after removing the mask, in hexadecimal with two lowercase digits, separated by whitespace. You can put them all on one line or use several, as above.

### Notes

- Don't change direction when you skip column 6: the pair (8,7) goes down, so the pair (5,4) goes up.
- When a codeword is wrong, the tester shows the 8 modules it's stored in.
