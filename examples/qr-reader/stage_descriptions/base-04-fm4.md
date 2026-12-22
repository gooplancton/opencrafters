In this stage, you'll read the **format information**: it says how the data in the symbol is encoded.

### What it contains

The format information is a 15-bit number. The first 5 bits are data, and the last 10 are for error correction (you'll use them in the next stage):

```
 0 0      0 1 0    1 1 0 1 1 1 0 0 1 0
level     mask     error correction
```

| Bits | Error correction level | Can repair about |
|------|------------------------|------------------|
| `01` | `L`                    | 7%               |
| `00` | `M`                    | 15%              |
| `11` | `Q`                    | 25%              |
| `10` | `H`                    | 30%              |

The **mask** is a number from 0 to 7. You'll use it soon.

Before the 15 bits are placed in the symbol, they're XORed with `101010000010010`, so that they're never all 0.

### Where it is

The bits go around the top left finder pattern. The most significant bit is number 14:

```
          column
          0  1  2  3  4  5  6  7  8
row 0     #  #  #  #  #  #  #  .  0
row 1     #  .  .  .  .  .  #  .  1
row 2     #  .  #  #  #  .  #  .  2
row 3     #  .  #  #  #  .  #  .  3
row 4     #  .  #  #  #  .  #  .  4
row 5     #  .  .  .  .  .  #  .  5
row 6     #  #  #  #  #  #  #  .  t
row 7     .  .  .  .  .  .  .  .  6
row 8     14 13 12 11 10 9  t  8  7
```

Skip the modules marked `t`: they're part of the **timing patterns**, the alternating dark and light lines in row 6 and column 6.

For example, the symbol from the previous stage has `#.#####..` in row 8 and, going up column 8 from row 7, `#####..` (skipping row 6). Without the `t` module in row 8, that makes:

```
symbol:   101111001111100
XOR with: 101010000010010
result:   000101001101110  -> level 00 (M), mask 010 (2)
```

### Tests

The tester will run your program with the `format` command:

```bash
$ ./your_program.sh format image.pgm
version: 1
error correction: M
mask: 2
```

The version follows from the size of the grid.

### Notes

- Dark modules are 1, light modules are 0.
