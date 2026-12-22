In this stage, you'll decide which pixels are dark and which are light, and find the symbol in the image.

### Thresholding

A QR code only has two colors, but a scanned image has many shades of gray. **Thresholding** compares every pixel to a limit: anything below it is dark.

A fixed limit like `128` doesn't work for an overexposed or underexposed image. Use the middle of the range that the image actually has:

```
threshold = (darkest + brightest) / 2
```

A pixel is **dark** when its value is below the threshold.

### The quiet zone

A QR code (a **symbol**, in the standard's terms) is surrounded by an empty margin, the **quiet zone**, at least 4 squares wide. In the first stages there's nothing else in the image, so the smallest rectangle that contains all dark pixels is exactly the symbol: its corner patterns reach all the way to three of its corners.

### Tests

The tester will run your program with the `bounds` command:

```bash
$ ./your_program.sh bounds image.pgm
dark pixels: 14464
symbol: 168x168 at 36,50
```

Print the number of dark pixels, then the width and height of the symbol and the position of its top left pixel: `<width>x<height> at <x>,<y>`. Positions count from 0, from the top left corner of the image.

Some images have low contrast: everything is dark gray, or everything is bright.

### Notes

- The margins aren't the same on every side.
