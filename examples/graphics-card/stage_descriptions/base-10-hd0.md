In this stage, you'll build the whole HDMI connection from your encoder and serializer, and plug in a monitor.

### The wires

The part of an HDMI cable that carries the picture has four channels. Every channel is a pair of wires that always carry opposite values, which cancels out a lot of interference. In your design, a single output stands for each pair.

| Channel    | Data while visible | `control[1]` | `control[0]` |
|------------|--------------------|--------------|--------------|
| `tmds[0]`  | blue               | `vsync`      | `hsync`      |
| `tmds[1]`  | green              | 0            | 0            |
| `tmds[2]`  | red                | 0            | 0            |
| `tmds_clk` | the pixel clock    |              |              |

The clock channel isn't encoded. It repeats once per word: 1 for five bits, and 0 for five bits. The monitor multiplies it by ten to know how fast the bits are coming.

### Two clocks

Your encoders work at the speed of the pixels, and the serializers at the speed of the bits. So this module has two clocks. Going from one clock to another is usually dangerous: if a value changes at the very moment when it's read, the result is unpredictable.

Here, it's safe. Both clocks come from the same source, and rise at exactly the same moment, once every ten bits. A register that's read at the moment of a clock edge gives the **old** value, on every edge. So it doesn't matter when a serializer reads the word, as long as it does it once every ten bits.

### The module

Write a module named `hdmi_tx` ("tx" is short for transmitter):

| Port          | Direction | Width  | Meaning                                |
|---------------|-----------|--------|----------------------------------------|
| `clk_pixel`   | input     | 1      | the pixel clock                        |
| `clk_bit`     | input     | 1      | the bit clock, ten times as fast       |
| `rst`         | input     | 1      | reset, for the registers of both clocks |
| `r`, `g`, `b` | input     | 8 each | the color of the current pixel         |
| `hsync`       | input     | 1      | the horizontal sync signal             |
| `vsync`       | input     | 1      | the vertical sync signal               |
| `visible`     | input     | 1      | 1 for pixels, 0 during the blanking    |
| `tmds`        | output    | 3      | the three data channels                |
| `tmds_clk`    | output    | 1      | the clock channel                      |

### Tests

The tester sends a small picture of its own through your module, and behaves like a real monitor. It looks for control codes to find out where the words start, checks that all channels are in step, decodes the words, and shows the picture that comes out.

The words may start at any bit, and the picture may arrive a few pixels late.

### Notes

- Wrong colors usually mean swapped channels.
- `tmds_clk` is a pattern of ten bits that never changes. You already have a module that can send those.
- HDMI monitors accept such a signal, even though it's really the older DVI format. HDMI adds sound and other data, hidden in the blanking.
- The cable has more wires, for example to ask the monitor which formats it supports. 640x480 is the one that every monitor has to understand.

Congratulations: you now have both halves of a graphics card! `test_card` makes a picture, and `hdmi_tx` sends one to a monitor. The tester checks them separately, but if you connect one to the other, your bars and the box can go through an HDMI cable.
