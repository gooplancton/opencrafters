In this stage, you'll draw your first picture: color bars, like the ones TV stations used to show at night.

### Racing the beam

How do you store a picture of 640x480 pixels? You don't. That would need almost a megabyte of memory, and you have none. Instead, your circuit gets the position of the beam, and answers with the color **at this position**. The picture exists only while it's being drawn.

So don't think "draw a yellow bar at 80". Think "I'm at `x`: which bar is that?".

### Colors

A pixel is made of three tiny lights: red, green and blue. Each has a brightness from 0 (off) to 255. Mixing light isn't like mixing paint: red and green together are yellow, and all three are white.

The eight bars are all the combinations of full and no brightness, from the brightest to the darkest. Each is 80 pixels wide:

| Bar | `x`        | Color   | `r` | `g` | `b` |
|-----|------------|---------|-----|-----|-----|
| 1   | 0 to 79    | white   | 255 | 255 | 255 |
| 2   | 80 to 159  | yellow  | 255 | 255 | 0   |
| 3   | 160 to 239 | cyan    | 0   | 255 | 255 |
| 4   | 240 to 319 | green   | 0   | 255 | 0   |
| 5   | 320 to 399 | magenta | 255 | 0   | 255 |
| 6   | 400 to 479 | red     | 255 | 0   | 0   |
| 7   | 480 to 559 | blue    | 0   | 0   | 255 |
| 8   | 560 to 639 | black   | 0   | 0   | 0   |

### The module

Write a module named `color_bars`. It's **combinational**: it has no clock, and the outputs depend only on the current input.

| Port          | Direction | Width  | Meaning                |
|---------------|-----------|--------|------------------------|
| `x`           | input     | 10     | the column             |
| `r`, `g`, `b` | output    | 8 each | the color at this column |

### Tests

The tester tries every visible column, and turns the results into a picture. If it isn't right, you'll see the expected picture, yours, and the difference. Pixels with an unknown value are pink.

### Notes

- What the module does for `x` from 640 on doesn't matter.
- Dividing by 80 works in simulation, but it's a large and slow circuit. A few comparisons are much cheaper. Do you see a pattern in the columns for `r`, `g` and `b`?
