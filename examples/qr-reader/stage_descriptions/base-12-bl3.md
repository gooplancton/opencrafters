In this stage, you'll read symbols up to version 10. They have more function patterns, and their data is divided into **blocks**.

### Larger versions

Versions 7 to 10 have more alignment patterns. Their centers are at every combination of these rows and columns, **except** the three that would overlap a finder pattern:

| Version | Size  | Rows and columns |
|---------|-------|------------------|
| 7       | 45x45 | 6, 22, 38        |
| 8       | 49x49 | 6, 24, 42        |
| 9       | 53x53 | 6, 26, 46        |
| 10      | 57x57 | 6, 28, 50        |

They also have two copies of the **version information**, each 3x6 modules. You already know the version, so you only need to skip them:

- rows 0 to 5, columns `size-11` to `size-9` (left of the top right finder pattern)
- rows `size-11` to `size-9`, columns 0 to 5 (above the bottom left finder pattern)

Versions 7 to 10 have no remainder bits.

### Blocks

Error correction works on blocks of up to 255 codewords, and smaller blocks are easier to repair. So the data of larger symbols is divided into several blocks, each with its own error correction codewords. In the table, `2x15 + 2x16` means 2 blocks with 15 data codewords, followed by 2 blocks with 16. **EC** is the number of error correction codewords in **each** block:

| Version | `L`           | EC | `M`           | EC | `Q`           | EC | `H`           | EC |
|---------|---------------|----|---------------|----|---------------|----|---------------|----|
| 1       | 1x19          | 7  | 1x16          | 10 | 1x13          | 13 | 1x9           | 17 |
| 2       | 1x34          | 10 | 1x28          | 16 | 1x22          | 22 | 1x16          | 28 |
| 3       | 1x55          | 15 | 1x44          | 26 | 2x17          | 18 | 2x13          | 22 |
| 4       | 1x80          | 20 | 2x32          | 18 | 2x24          | 26 | 4x9           | 16 |
| 5       | 1x108         | 26 | 2x43          | 24 | 2x15 + 2x16   | 18 | 2x11 + 2x12   | 22 |
| 6       | 2x68          | 18 | 4x27          | 16 | 4x19          | 24 | 4x15          | 28 |
| 7       | 2x78          | 20 | 4x31          | 18 | 2x14 + 4x15   | 18 | 4x13 + 1x14   | 26 |
| 8       | 2x97          | 24 | 2x38 + 2x39   | 22 | 4x18 + 2x19   | 22 | 4x14 + 2x15   | 26 |
| 9       | 2x116         | 30 | 3x36 + 2x37   | 22 | 4x16 + 4x17   | 20 | 4x12 + 4x13   | 24 |
| 10      | 2x68 + 2x69   | 18 | 4x43 + 1x44   | 26 | 6x19 + 2x20   | 24 | 6x15 + 2x16   | 28 |

### Interleaving

A stain destroys codewords that are next to each other. To spread the damage, the blocks are **interleaved**: the symbol contains the first codeword of every block, then the second one of every block, and so on. When the shorter blocks run out of data, they're skipped.

For three blocks with 2, 2 and 3 data codewords (`A`, `B`, `C`) and 2 error correction codewords each (`a`, `b`, `c`):

```
A1 B1 C1 A2 B2 C2 C3 a1 b1 c1 a2 b2 c2
```

To read the text, take the blocks apart, and put the data of the blocks behind each other: `A1 A2 B1 B2 C1 C2 C3`.

### Longer character counts

From version 10 on, the character counts of the segments are longer:

| Mode         | Versions 1 to 9 | Version 10 |
|--------------|-----------------|------------|
| Numeric      | 10 bits         | 12 bits    |
| Alphanumeric | 9 bits          | 11 bits    |
| Byte         | 8 bits          | 16 bits    |

### Tests

The tester will run the `codewords` command on symbols of versions 7 to 10. It expects the codewords in the order they have in the symbol, **before** taking the blocks apart.

It will also run the `decode` command on symbols of versions 3 to 10, with any level:

```bash
$ ./your_program.sh decode image.pgm
https://warehouse/label parity?
```

### Notes

- Keep the error correction codewords of each block too, if you're going to do the error correction extension.
- Versions 11 to 40 work the same way, with larger tables. The tester doesn't use them.
