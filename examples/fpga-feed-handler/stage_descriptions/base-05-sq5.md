In this stage, you'll read the sequence number of each feed packet.

### The feed packet header

Your filter now outputs feed packets. Each one starts with a 16-byte header:

| Offset | Size | Field       |                                         |
|--------|------|-------------|-----------------------------------------|
| 0      | 8    | `seq`       | sequence number                         |
| 8      | 8    | `send_time` | nanoseconds since the epoch (unused)    |
| 16     | …    | messages    | next stage                              |

Unlike network headers, the feed is **little-endian**: the first byte is the *lowest* byte. A neat way to assemble a little-endian integer from a stream is a shift register that shifts **right**: each new byte enters at the top, and after 8 bytes the first one has moved down to bits 7:0.

{{#language_is_systemverilog}}
```systemverilog
seq <= {in_data, seq[63:8]};
```
{{/language_is_systemverilog}}
{{#language_is_spade}}
```spade
let upper: uint<56> = trunc(seq >> 8);
reg(clk) seq: uint<64> = if ... { in_data.concat(upper) } else { seq };
```
(use `decl seq;` to refer to the register before its definition)
{{/language_is_spade}}

### Ports

Write a module named `seq_tracker`. The input is a payload stream (`in_valid`, `in_data`, `in_last`), like your filter's output.

| Port        | Direction | Width | Meaning                                                    |
|-------------|-----------|-------|------------------------------------------------------------|
| `seq_valid` | output    | 1     | 1 for one cycle, the cycle after the 8th byte of a packet  |
| `seq`       | output    | 64    | the packet's sequence number (when `seq_valid` is 1)        |
| `gap`       | output    | 1     | with `seq_valid`: this `seq` isn't the previous one + 1     |

`gap` is 0 for the first packet after reset.

### Tests

The tester sends packets with consecutive sequence numbers, gaps, duplicates and big jumps.
