Without the format information, nothing else in the symbol can be read. So it's stored twice, with error correction. In this stage, you'll read it even when some of its bits are wrong.

### The second copy

The other copy is split between the other two finder patterns. Its bits are in the same order:

- Bits 14 to 8 are in **column 8**, going **up** from the last row: rows `size-1` to `size-7`.
- Bits 7 to 0 are in **row 8**, going **right**: columns `size-8` to `size-1`.

The module just above bit 8, at row `size-8` and column 8, is always dark and isn't part of the format information.

### Calculating the error correction bits

The last 10 bits are calculated from the first 5 with a **BCH code**. It's a division in binary, where subtracting is XOR: put ten zeros behind the 5 data bits, and divide by the generator `10100110111`. The remainder is the error correction part.

For example, for the data bits `00010`:

```
  000100000000000
     10100110111       <- aligned with the highest 1 bit
  ---------------
  000001001101110      <- fewer than 11 bits left, so this is the remainder
```

If there are still 11 bits or more, align the generator with the highest 1 bit and XOR again. Here, the valid word is `00010` followed by `1001101110`: `000101001101110`.

### Fixing errors

There are only 32 possible values for the 5 data bits, so there are only 32 valid 15-bit words. Any two of them differ in at least 7 bits. When up to 3 bits are wrong, the original is still closer than all the others.

So you don't need a clever algorithm. Compare what you read with all 32 valid words, and pick the one with the fewest different bits.

### Tests

The tester will run the `format` command, like in the previous stage, on damaged symbols:

- Some have up to 3 wrong bits in each copy.
- Some have one copy that's damaged beyond repair: it has more than 3 differences with every valid word. The other copy has up to 3 wrong bits.

The output is the same as before.

### Notes

- Compare both copies with every valid word, and use the best match overall.
- Don't forget the XOR with `101010000010010`.
