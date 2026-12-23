Welcome! Over this challenge you'll build a graphics card that talks to an HDMI monitor. It won't have a processor or any software: the picture is computed by logic gates, at exactly the moment when it's needed.

(If registers, clocks and waveforms are new to you, "Build your own UART" is a gentler first hardware course.)

In this stage, you'll build its heart: two counters that say which pixel is being drawn.

### Drawing a picture, pixel by pixel

A monitor receives one pixel at a time: the top line from left to right, then the next line, down to the bottom. Then it starts again at the top, 60 times per second. In old monitors, a beam of electrons really moved across the screen like this, so we still talk about the **beam**.

Our picture has 640x480 pixels. But after each line, the beam used to need time to fly back to the left, and after the last line, back to the top. Modern monitors don't have a beam, but the pauses are still there. They're called **blanking**. Including them, there are 800 positions per line and 525 lines:

```
              x = 0              639        799
      y = 0   +--------------------+---------+
              |                    |         |
              |   visible pixels   |  blank  |
              |                    |         |
        479   +--------------------+         |
              |            blank             |
        524   +------------------------------+
```

With one position per clock cycle, 60 pictures per second need 800 x 525 x 60 = 25.2 million cycles per second.

### The module

| Port  | Direction | Width | Meaning                                                |
|-------|-----------|-------|--------------------------------------------------------|
| `clk` | input     | 1     | the clock, one cycle per position                      |
| `rst` | input     | 1     | reset: while it's 1, a clock edge sets `x` and `y` to 0 |
| `x`   | output    | 10    | the column, from 0 to 799                              |
| `y`   | output    | 10    | the line, from 0 to 524                                |

`x` goes up by one in every cycle. After 799 it's 0 again, and only then `y` goes up. After the last position of line 524, both are 0.

### Tests

The tester simulates a module named `video_timing` for a complete picture, and compares `x` and `y` in every cycle. Then it resets it in the middle of a line. When something's wrong, it shows a **waveform**: the value of every signal, cycle by cycle.

### Notes

- Run `opencrafters test` to try your code before you commit it.
{{#language_is_systemverilog}}
- The code is in `src/video_timing.sv`. Every module goes into its own file.
{{/language_is_systemverilog}}
{{#language_is_spade}}
- The tester simulates the Verilog that the Spade compiler generates, so you'll see Verilog names in some error messages.
- A unit with several outputs returns a struct. The names of its fields don't matter to the tester, but their **order** does: use the order in the table.
{{/language_is_spade}}
