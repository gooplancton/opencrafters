Welcome to the QR code reader challenge! You'll start with nothing but pixels and work your way up to the text inside:

```
pixels -> dark and light -> module grid -> codewords -> data -> text
```

In this stage, you'll read an image file.

### The PGM format

The tester gives you images in the binary **PGM** format (portable graymap), so you don't need an image library. A file has a short text header, followed by one byte per pixel:

```
P5
# an optional comment
290 290
255
<290 x 290 bytes>
```

- `P5` identifies the format.
- Then come three decimal numbers: the **width**, the **height** and the value that stands for white (always `255` in this challenge, even if no pixel in the image is that bright).
- The parts of the header are separated by whitespace: spaces, newlines, or both.
- Between them there can be comments, from a `#` to the end of the line.
- After the last number there's **exactly one** whitespace character. The pixels start right after it.

Pixels are stored row by row from the top, left to right. `0` is black and `255` is white.

### Tests

The tester will run your program with the `info` command:

```bash
$ ./your_program.sh info image.pgm
size: 260x252
darkest: 12
brightest: 243
```

Print the width and height, and the lowest and highest pixel values in the image. When the file doesn't start with `P5`, your program must exit with a non-zero status code.

### Notes

- Pixel values can look like whitespace (`10` is a newline!), so don't skip more than one character after the last number.
- The tester leaves its images in `$TMPDIR/opencrafters-qr-reader/<stage>/`. From the next stage on they contain real QR codes, which you can scan with your phone.
