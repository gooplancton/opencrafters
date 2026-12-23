In this stage, the encoder learns what to do during the blanking, when there are no pixels to send.

### Control codes

There's no separate wire for `hsync` and `vsync` on an HDMI cable. They're sent during the blanking, on a channel that would be idle anyway. Each channel can carry two **control** bits, and there are four special words for their combinations:

| `control` | `word`       |
|-----------|--------------|
| `00`      | `1101010100` |
| `01`      | `0010101011` |
| `10`      | `0101010100` |
| `11`      | `1010101011` |

Do they look like the opposite of what you've just built? They have many transitions, more than any pixel ever does. So the monitor can always tell them apart from pixels.

They have another important job. The monitor receives an endless stream of bits, and doesn't know where a word begins. A pattern that's impossible inside a pixel is exactly what it needs to find out. That's one reason why the blanking still exists in the digital world.

### The module

Extend `tmds_encoder`:

- If `visible` is 1, encode `data` as before.
- If `visible` is 0, `word` is the control code for `control`, one cycle later as well. The `balance` goes back to **0**, so that every line starts fresh.

### Tests

The tester sends all four codes, then a mix of pixels and gaps of different lengths.

### Notes

- While `visible` is 0, `data` has random values. It must have no effect.
- The balance of the control codes themselves isn't counted.
