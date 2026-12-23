In this stage, you'll put it all together: a device that receives text over its serial port and sends it back in UPPERCASE.

### The echo device

Name it `echo`:

| Port      | Direction | Width | Meaning           |
|-----------|-----------|-------|-------------------|
| `clk`     | input     | 1     | clock             |
| `rst`     | input     | 1     | synchronous reset |
| `divisor` | input     | 16    | cycles per bit    |
| `rx`      | input     | 1     | incoming line     |
| `tx`      | output    | 1     | outgoing line     |

```
rx ──▶ uart_rx ──▶ to upper case ──▶ fifo ──▶ uart_tx ──▶ tx
```

Build `echo` from your existing modules: an **instance** of `uart_rx`, a FIFO, and an instance of `uart_tx`. Letters `a` to `z` become `A` to `Z` (subtract 32), and every other byte goes through unchanged.

Why the FIFO? The tester sends the text **back to back**, with no pause between frames. While your transmitter is busy sending one byte, the receiver is already collecting the next ones: they need somewhere to wait.

{{#language_is_systemverilog}}
Instantiating a module looks like this:

```systemverilog
uart_rx receiver (.clk(clk), .rst(rst), .divisor(divisor), .rx(rx), .data(rx_data), .valid(rx_valid), .error());
```

(`.clk` alone is short for `.clk(clk)`.)
{{/language_is_systemverilog}}
{{#language_is_spade}}
Instantiating an entity looks like this:

```spade
let received = inst uart_rx(clk, rst, divisor, rx);
```

The FIFO and the transmitter feed each other (the transmitter reads the FIFO's head, and the FIFO pops when the transmitter is ready), so declare them first with `decl buffered, sender;`.
{{/language_is_spade}}

### Tests

The tester sends a string of 14 to 22 characters and decodes what comes back on `tx`.

Congratulations: you've built a complete serial device from scratch! Next steps on real hardware: synthesize it with [Yosys](https://github.com/YosysHQ/yosys) for a cheap FPGA board and talk to it from your computer's terminal. One thing to add first: a real `rx` line can change right at a clock edge, and then parts of your circuit may disagree about its value. The usual cure is to pass `rx` through two registers in a row before anything else reads it.
