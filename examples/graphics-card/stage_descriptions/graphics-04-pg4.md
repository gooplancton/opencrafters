In this last stage, you'll build a complete game console: Pong, the first video game that was a big success, in 1972. The original had no processor and no software either, only logic chips. Then you'll connect it to your HDMI output.

### The game

Two paddles, a ball, and a score. Everything is white on black. All positions are those of the top left corner:

| Object       | Size  | Position after a reset | Moves                                    |
|--------------|-------|------------------------|------------------------------------------|
| left paddle  | 8x64  | (32, 208)              | up and down                              |
| right paddle | 8x64  | (600, 208)             | up and down                              |
| ball         | 8x8   | (316, 236)             | starts to the right and down             |
| net          | 4 wide | `x` from 318 to 321, in the first 16 of every 32 lines, starting with line 0 | never |
| left score   | 32x32 | (256, 16)              | never, starts at 0                       |
| right score  | 32x32 | (352, 16)              | never, starts at 0                       |

The scores are characters from the same font as in "Text", four times as large: each pixel of the font becomes 4x4 pixels. The digit `0` has the character code 48, and the others follow.

### The rules

In every cycle with `frame` = 1, these things happen, in this order:

1. **Paddles**: each one moves by 4 pixels if exactly one of its buttons is pressed. It can't leave the screen.
2. **Ball**: it moves by 4 pixels horizontally **and** 4 pixels vertically.
3. **Walls**: if the ball now touches the top or bottom edge of the screen, it reverses its vertical direction.
4. **Paddle hits**: the ball reverses its horizontal direction if it touches the front of a paddle. For the left one, that's when the ball is at `x` = 40 and flying left. For the right one, it's at `x` = 592 and flying right. In both cases, the ball and the paddle (at its new position) must have at least one line in common.
5. **Points**: if the ball is now at `x` = 0, the right player gets a point. If it's at `x` = 632, the left one does. After 9 comes 0. The ball goes back to (316, 236), and reverses its horizontal direction. Its vertical direction stays as it is.

A ball that has passed a paddle can't be saved anymore.

### The modules

First, write `pong`. It works like the layers before:

| Port        | Direction | Width | Meaning                                                             |
|-------------|-----------|-------|---------------------------------------------------------------------|
| `clk`       | input     | 1     | the clock                                                           |
| `rst`       | input     | 1     | reset: starts a new game                                            |
| `frame`     | input     | 1     | 1 for one cycle per picture                                         |
| `buttons`   | input     | 4     | bit 0: left up, bit 1: left down, bit 2: right up, bit 3: right down |
| `x`, `y`    | input     | 10 each | the position of the beam                                          |
| `font_row`  | input     | 8     | the byte of the font at `font_addr`                                 |
| `font_addr` | output    | 11    | an address in the font                                              |
| `pixel`     | output    | 1     | 1 for white, 0 for black                                            |

Then connect everything in a module named `graphics_card`: the timing, the game, and the HDMI transmitter. As in "The first picture", the game moves at `x` = 0 and `y` = 480.

| Port        | Direction | Width | Meaning                                   |
|-------------|-----------|-------|-------------------------------------------|
| `clk_pixel` | input     | 1     | the pixel clock                           |
| `clk_bit`   | input     | 1     | the bit clock, ten times as fast          |
| `rst`       | input     | 1     | reset                                     |
| `buttons`   | input     | 4     | as above                                  |
| `font_row`  | input     | 8     | the byte of the font at `font_addr`       |
| `font_addr` | output    | 11    | an address in the font                    |
| `tmds`      | output    | 3     | the three data channels                   |
| `tmds_clk`  | output    | 1     | the clock channel                         |

### Tests

First, the tester plays a long game of Pong. It checks the picture after hits, misses and bounces, including very close ones.

Then it connects a monitor to the finished card, and receives two complete pictures: more than 33 million bits. What you see at the end has gone through every part you've built.

### Notes

- All positions are multiples of 4 (except for the net), so the ball always reaches the edges and the paddles exactly.
- `font_addr` only matters where the scores are. Everywhere else, it can be anything.
- Congratulations! You've built a graphics card, down to the last bit on the cable. To try it on a real FPGA board, you'd need a font memory, a clock generator for the two clocks, and the board's output circuits for the HDMI pins.
- For fun: give the paddles colors, draw the ball as a sprite, or put a landscape behind the game. (The tests expect the plain version, so keep a copy.)
