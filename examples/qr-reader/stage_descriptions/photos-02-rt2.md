In this stage, you'll read symbols at any angle.

### Measuring modules

At an angle, the runs in a row of pixels are longer than 7 modules. Measure along the symbol instead: walk from the center of one finder pattern in the direction of another one. You pass through 1.5 dark modules, then a light one, and then a dark one. The distance to the end of that last run is 3.5 modules. Measure in both directions, for both finder patterns, and take the average.

### The version

The centers of two finder patterns are `size - 7` modules apart. Divide the distance between them by the module size and round to the nearest valid size (`17 + 4 * version`).

### Sampling

The centers of the finder patterns are 3.5 modules from the edges of the symbol. This gives you the position of any point in the symbol. For the module in row `r` and column `c`:

```
right = (top_right - top_left) / (size - 7)       # one module to the right
down  = (bottom_left - top_left) / (size - 7)     # one module down

center = top_left + right * (c + 0.5 - 3.5) + down * (r + 0.5 - 3.5)
```

### Tests

The tester will run the `decode` command on rotated symbols of versions 1 to 6:

```bash
$ ./your_program.sh decode photo.pgm
museum ticket
```

### Notes

- If you're not sure about the version, try the nearest ones too. The timing patterns, which alternate between dark and light in row 6 and column 6, tell you which one is right.
- The symbols from earlier stages must still work. This method can read them as well, but with random data, something in the symbol can look like a finder pattern. Look for three patterns that fit together, and try other combinations if the result doesn't make sense.
- Do the error correction extension first if you can: it fixes modules that you read wrong.
