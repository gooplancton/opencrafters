In this stage, you'll give a circuit **memory** with a register, and build a counter.

### Clocks and registers

Combinational logic has no memory: change the inputs and the output follows. To remember anything, hardware uses **registers** (flip-flops): storage elements that only update on the **rising edge of the clock**, a signal that goes up and down millions of times per second. Between edges, a register holds its value, whatever its inputs do.

The pattern of almost every digital circuit:

```
      +---------------+
  +-->| combinational |--+
  |   |     logic     |  | next value
  |   +---------------+  v
  |                  +----------+
  +------------------| register |<-- clk
     current value   +----------+
```

On every clock edge, the register takes the value computed from its current value and the inputs.

### The counter

| Port    | Direction | Width | Meaning                              |
|---------|-----------|-------|--------------------------------------|
| `clk`   | input     | 1     | clock                                |
| `rst`   | input     | 1     | synchronous reset, active high       |
| `en`    | input     | 1     | count when 1                         |
| `count` | output    | 8     | the current count                    |

On each rising clock edge: if `rst` is 1, `count` becomes 0; otherwise, if `en` is 1, `count` increases by 1. It wraps from 255 to 0.

{{#language_is_systemverilog}}
In SystemVerilog, describe registers with `always_ff @(posedge clk)` and assign them with non-blocking assignments (`<=`):

```systemverilog
always_ff @(posedge clk) begin
    if (rst)     count <= 8'd0;
    else if (en) count <= count + 8'd1;
end
```

`8'd0` is an 8-bit decimal 0. Always use `<=` in `always_ff`: every register then updates at the same instant, from the values before the edge.
{{/language_is_systemverilog}}
{{#language_is_spade}}
In Spade, a register is declared with `reg(clk)`, an optional reset value, and the expression for its next value. It can refer to itself:

```spade
entity counter(clk: clock, rst: bool, en: bool) -> uint<8> {
    reg(clk) count: uint<8> reset(rst: 0) = if en { trunc(count + 1) } else { count };
    count
}
```

Units with registers are `entity`s rather than `fn`s. Spade never silently loses bits: `count + 1` is a `uint<9>`, so `trunc` cuts it back to 8 bits, which gives you the wrap-around.
{{/language_is_spade}}

### Tests

The tester resets your counter, then checks `count` on every cycle while toggling `en`, including a reset in the middle and the wrap-around from 255 to 0.
