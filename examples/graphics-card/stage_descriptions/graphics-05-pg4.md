In this last stage, you'll finish your graphics card: a complete game console, with a real HDMI signal at its output.

### Putting it together

You've built every part already. Now they only need wires between them:

```
video_timing --+-- x, y --> pong -- pixel --+--> hdmi_tx --> tmds, tmds_clk
               |                            |
               +-- hsync, vsync, visible ---+
```

As in "The first picture", the game moves at `x` = 0 and `y` = 480. The font is still a memory of the tester, so its address and its value go in and out of your card.

### The module

Write a module named `graphics_card`:

| Port        | Direction | Width | Meaning                                   |
|-------------|-----------|-------|-------------------------------------------|
| `clk_pixel` | input     | 1     | the pixel clock                           |
| `clk_bit`   | input     | 1     | the bit clock, ten times as fast          |
| `rst`       | input     | 1     | reset                                     |
| `buttons`   | input     | 4     | the same four buttons as for `pong`       |
| `font_row`  | input     | 8     | the byte of the font at `font_addr`       |
| `font_addr` | output    | 11    | an address in the font                    |
| `tmds`      | output    | 3     | the three data channels                   |
| `tmds_clk`  | output    | 1     | the clock channel                         |

### Tests

The tester holds down some buttons and connects a monitor to your card. The monitor receives two complete pictures of the game, more than 33 million bits, and decodes them from nothing but the four wires.

### Notes

- There are two clocks. Which one does each part need?
- `pixel` is a single bit, but the transmitter needs three colors with 8 bits each. White is 255 for all three.

### What you've built

Look at what every pixel goes through now. Two counters move the beam. The game decides, at exactly that moment, if there's a paddle, a ball or a digit. Three encoders reduce the bit flips and keep the cable balanced, and four serializers send ten bits per pixel. All that happens 25 million times per second, without a processor, a program or a memory for the picture.

Congratulations! You've built a graphics card, down to the last bit on the cable. To try it on a real FPGA board, you'd need a font memory, a clock generator for the two clocks, and the board's output circuits for the HDMI pins.

For fun: give the paddles colors, draw the ball as a sprite, or put a landscape behind the game. (The tests expect the plain version, so keep a copy.)
