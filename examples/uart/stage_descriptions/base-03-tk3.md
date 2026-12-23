In this stage, you'll build a **tick generator**: a pulse every N clock cycles.

### Why?

Your circuit's clock is fast (tens of MHz on an FPGA, a chip whose circuit you can reprogram), but a serial port sends bits slowly: at 115200 baud (bits per second), a bit lasts about 434 cycles of a 50 MHz clock. Circuits that do things at a slower rate don't use a slower clock. They use **enable pulses**: a signal that's high for one cycle every N cycles. The number of cycles per bit is called the **divisor**.

Name your circuit `tick_gen`:

| Port      | Direction | Width | Meaning                                    |
|-----------|-----------|-------|--------------------------------------------|
| `clk`     | input     | 1     | clock                                      |
| `rst`     | input     | 1     | synchronous reset                          |
| `divisor` | input     | 16    | period of the ticks, in cycles (≥ 2)       |
| `tick`    | output    | 1     | high for one cycle every `divisor` cycles  |

```
divisor = 4
clk   __‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾
cycle   0   1   2   3   4   5   6   7
tick  ____________‾‾‾‾____________‾‾‾‾
```

A good design: a counter that goes 0, 1, …, divisor − 1 and then back to 0, with `tick` high when the counter is at `divisor - 1`. That comparison is combinational logic on the register's output.

{{#language_is_spade}}
In Spade, `divisor - 1` is a `uint<17>` (subtraction can underflow), so `trunc` it back to 16 bits before comparing.
{{/language_is_spade}}

### Tests

For several divisors, the tester checks that ticks are exactly one cycle long and exactly `divisor` cycles apart, and that the first one comes within `divisor` cycles after reset.
