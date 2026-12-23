In this stage, you'll send a word of ten bits through a single wire.

### Serial data

Ten bits per pixel on one wire means that the bits must be ten times as fast as the pixels: at 25.2 million pixels per second, that's 252 million bits per second. So this module gets a different clock than the ones before, with ten cycles per pixel. In this challenge it's called the **bit clock**.

The **lowest** bit goes first. For the word `1101010100`, the wire shows 0, 0, 1, 0, 1, 0, 1, 0, 1, 1.

The next word follows immediately, without a gap or a start bit. (If you've built the UART: that one needs start bits because there can be pauses. Here, there are none.)

### The module

Write a module named `serializer`:

| Port     | Direction | Width | Meaning                    |
|----------|-----------|-------|----------------------------|
| `clk`    | input     | 1     | the bit clock              |
| `rst`    | input     | 1     | reset                      |
| `word`   | input     | 10    | the word to send           |
| `serial` | output    | 1     | the wire                   |

The exact timing:

```
cycle    rst=1 |  0    1    2    3   ...   9    10   11   12
word           |  A    -    -    -         -    B    -    -
serial         |       A0   A1   A2  ...   A8   A9   B0   B1
```

- In the first cycle after the reset, the module reads the first word. From then on, it reads one in every tenth cycle.
- Bit 0 appears in the cycle after that, then bit 1, and so on.
- In the other nine cycles, `word` can have any value. So you have to remember what you've read.

### Tests

The tester sends about 40 words, with random values on `word` in between, and checks the wire in every cycle.

### Notes

- A real graphics chip often uses a clock of only five times the pixel rate, and sends a bit on both the rising and the falling edge. FPGAs have special output circuits for that.
