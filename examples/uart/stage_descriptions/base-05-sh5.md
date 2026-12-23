In this stage, you'll turn a stream of bits into a byte with a **shift register**.

### Shift registers

A UART sends a byte one bit at a time, **least significant bit first**. To collect them, use an 8-bit register that, whenever a new bit arrives, shifts everything one position toward the LSB and puts the new bit at the top. After 8 shifts, the first bit received has moved all the way down to bit 0.

```
shift 1st bit (b0):  b0 . . . . . . .
shift 2nd bit (b1):  b1 b0 . . . . . .
...
after 8 shifts:      b7 b6 b5 b4 b3 b2 b1 b0
```

Name your circuit `shift_in`:

| Port     | Direction | Width | Meaning                                    |
|----------|-----------|-------|--------------------------------------------|
| `clk`    | input     | 1     | clock                                      |
| `rst`    | input     | 1     | synchronous reset (data = 0)               |
| `bit_in` | input     | 1     | the incoming bit                           |
| `shift`  | input     | 1     | when 1, shift `bit_in` in on the next edge |
| `data`   | output    | 8     | the register's contents                    |

On a rising edge with `shift` high: `data` becomes `{bit_in, data[7:1]}`. Otherwise it holds its value.

{{#language_is_systemverilog}}
In SystemVerilog, `{a, b}` concatenates bits and `data[7:1]` selects bits 7 down to 1.
{{/language_is_systemverilog}}
{{#language_is_spade}}
In Spade, `data >> 1` shifts right, and `.concat()` joins integers (`x.concat(y)` puts `x` in the high bits). Spade wants to know every width, so name intermediate values with their type, and use `decl` to refer to a register before the line that defines it:

```spade
decl data;
let lower: uint<7> = trunc(data >> 1);
reg(clk) data: uint<8> reset(rst: 0) = if shift { top_bit.concat(lower) } else { data };
```

Here, `top_bit` has to be a `uint<1>`: a `bool` isn't an integer, so it has no `.concat()`. An `if` converts any `bool`: `let digit: uint<1> = if flag { 1 } else { 0 };`.
{{/language_is_spade}}

### Tests

The tester shifts random bits in, sometimes pausing, and checks `data` every cycle.
