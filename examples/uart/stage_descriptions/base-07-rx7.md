In this stage, you'll build the other half: a UART **receiver**.

### Sampling in the middle

The receiver has no clock from the transmitter, so it must find the bits by timing alone:

1. Wait for the line to fall from 1 to 0: the start of the **start bit**.
2. Wait half a bit (`divisor / 2` cycles), to the middle of the start bit. If the line is back to 1, it was a glitch: go back to waiting.
3. Then sample the line every `divisor` cycles: in the middle of each of the 8 data bits, LSB first. Shift them into a register (stage 5!).
4. Sample the stop bit in its middle, and output the byte.

Sampling in the middle of each bit leaves the most margin if the transmitter's clock is slightly off.

```
rx      ‾‾‾\_______/‾‾‾‾‾‾‾\_______ ... _______/‾‾‾‾‾‾‾‾‾
           |   ^       ^       ^                   ^
           |  start    b0      b1                 stop
           falling edge: start counting
```

### Ports

Name your circuit `uart_rx`:

| Port      | Direction | Width | Meaning                                    |
|-----------|-----------|-------|--------------------------------------------|
| `clk`     | input     | 1     | clock                                      |
| `rst`     | input     | 1     | synchronous reset                          |
| `divisor` | input     | 16    | cycles per bit                             |
| `rx`      | input     | 1     | the serial line                            |
| `data`    | output    | 8     | the received byte                          |
| `valid`   | output    | 1     | 1 for exactly one cycle per received byte  |

When `valid` is 1, `data` must hold the byte. `valid` must come after the middle of the last data bit, and by the end of the stop bit.

{{#language_is_spade}}
Return a struct with fields in the order of the table: `data`, then `valid`. The next stage adds a third field.
{{/language_is_spade}}

### Tests

The tester sends frames, sometimes back to back, and checks every `valid` pulse and its `data`.
