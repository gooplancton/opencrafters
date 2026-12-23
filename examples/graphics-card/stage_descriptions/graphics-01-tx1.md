In this extension, you'll draw more interesting pictures. In this stage, you'll build a text screen, as in the first home computers.

### Characters instead of pixels

A text screen doesn't store pixels, only characters. Each one covers 8x8 pixels, so there are 640 / 8 = **80 columns** and 480 / 8 = **60 rows**. 4,800 bytes are enough for the entire screen.

What the characters look like is stored in a second memory, the **font**. Each character has 8 bytes there, one per line of pixels. In each byte, the highest bit is the **leftmost** pixel:

```
'A' = 65      address     bits
              65*8 + 0    00111000     ..###...
              65*8 + 1    01000100     .#...#..
              65*8 + 2    01000100     .#...#..
              65*8 + 3    01111100     .#####..
              65*8 + 4    01000100     .#...#..
              65*8 + 5    01000100     .#...#..
              65*8 + 6    01000100     .#...#..
              65*8 + 7    00000000     ........
```

So every pixel takes two steps: which character is here? And what does it look like at this spot?

### Memories

Both memories are part of the tester. Your module outputs an address, and gets the value at this address back in the same cycle.

The text memory starts with the top row, from left to right, followed by the next row. The one for the font has the 8 bytes of character 0, then those of character 1, and so on.

### The module

Write a combinational module named `text_layer`:

| Port        | Direction | Width | Meaning                                         |
|-------------|-----------|-------|-------------------------------------------------|
| `x`, `y`    | input     | 10 each | the position of the beam                      |
| `char_code` | input     | 8     | the character at `char_addr`                    |
| `font_row`  | input     | 8     | the byte of the font at `font_addr`             |
| `char_addr` | output    | 13    | the address of a character in the text memory   |
| `font_addr` | output    | 11    | the address of a byte in the font               |
| `pixel`     | output    | 1     | 1 if the character has a pixel here, otherwise 0 |

### Tests

The tester scans the whole screen, and shows the resulting picture. The text memory contains some readable text, all characters of the font, and a few rows of random characters.

### Notes

- 8 is a power of two, so dividing by 8 and the remainder don't need any logic. Which bits of `x` are the column, and which are the position inside the character?
- 80 isn't a power of two, so `char_addr` needs a real calculation. But 80 = 64 + 16.
- Only visible positions are tested.
