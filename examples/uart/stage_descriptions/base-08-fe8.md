In this stage, you'll detect **framing errors**.

### Framing errors

The stop bit is there so the line returns to idle (1) between frames. If the receiver samples a 0 where the stop bit should be, something's wrong: the two sides disagree on the baud rate, there's noise, or the line was broken. That's a **framing error**, and the received byte can't be trusted.

Add an `error` output to `uart_rx`:

| Port    | Direction | Width | Meaning                                                         |
|---------|-----------|-------|-----------------------------------------------------------------|
| `error` | output    | 1     | 1 for one cycle when a frame's stop bit is 0 (instead of `valid`) |

When the stop bit is 0, pulse `error` instead of `valid`, then go back to waiting for a start bit.

{{#language_is_spade}}
Add the field at the end of your struct: `data`, `valid`, `error`.
{{/language_is_spade}}

### Tests

The tester mixes valid frames with frames whose stop bit is 0, and checks that each one produces the right pulse.
