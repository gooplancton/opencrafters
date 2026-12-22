In this stage, you'll read larger symbols: versions 2 to 6.

### Alignment patterns

From version 2 on, symbols have **alignment patterns**. They help readers deal with distortion (you'll use them for that if you do the photos extension). They're 5x5 modules:

```
#####
#...#
#.#.#
#...#
#####
```

In versions 2 to 6 there's one, near the bottom right corner. The row and the column of its center are the same:

| Version | Size  | Center |
|---------|-------|--------|
| 2       | 25x25 | 18     |
| 3       | 29x29 | 22     |
| 4       | 33x33 | 26     |
| 5       | 37x37 | 30     |
| 6       | 41x41 | 34     |

Alignment patterns are function patterns: the mask doesn't apply to them, and there's no data in them.

### Remainder bits

The data modules of these versions don't divide evenly into codewords. After the last codeword, there are 7 modules left. Ignore them.

### Data codewords

This is the number of data codewords for the symbols that the tester decodes in this stage:

| Version | `L` | `M` | `Q` | `H` |
|---------|-----|-----|-----|-----|
| 2       | 34  | 28  | 22  | 16  |
| 3       | 55  | 44  |     |     |
| 4       | 80  |     |     |     |
| 5       | 108 |     |     |     |

The other ones have their data divided into blocks. That's for the next stage.

### Tests

The tester will run the `codewords` command on symbols of versions 2 to 6, with any level:

```bash
$ ./your_program.sh codewords image.pgm
41 17 07 87 07 ...
```

It will also run the `decode` command on symbols from the table above.

### Notes

- The alignment pattern can cover one module of a column pair but not the other. If you check every module separately, this works without any special cases.
