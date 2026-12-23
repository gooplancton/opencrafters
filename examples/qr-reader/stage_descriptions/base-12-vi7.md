In this stage, you'll read the codewords of even larger symbols: versions 7 to 10. They have more function patterns to skip.

### More alignment patterns

The larger a symbol is, the more alignment patterns it needs. Their centers are at every combination of these rows and columns, **except** the three that would overlap a finder pattern:

| Version | Size  | Rows and columns |
|---------|-------|------------------|
| 7       | 45x45 | 6, 22, 38        |
| 8       | 49x49 | 6, 24, 42        |
| 9       | 53x53 | 6, 26, 46        |
| 10      | 57x57 | 6, 28, 50        |

### Version information

Counting modules in a photo of a large symbol is error-prone. So from version 7 on, symbols also have two copies of the **version information**, each 3x6 modules. You already know the version, so you only need to skip them:

- rows 0 to 5, columns `size-11` to `size-9` (left of the top right finder pattern)
- rows `size-11` to `size-9`, columns 0 to 5 (above the bottom left finder pattern)

### Remainder bits

In versions 7 to 10, the data modules divide evenly into codewords, so there are no remainder bits.

### Tests

The tester will run the `codewords` command on symbols of versions 7 to 10, with any level:

```bash
$ ./your_program.sh codewords image.pgm
43 57 66 07 82 ...
```

Print the codewords in the order they have in the symbol, as before. You don't need to decode the text of these symbols yet.

### Notes

- Some alignment patterns lie on the timing patterns in row 6 and column 6. Both are function patterns, so it doesn't matter which one a module belongs to.
