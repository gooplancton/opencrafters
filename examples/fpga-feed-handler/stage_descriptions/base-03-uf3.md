In this stage, you'll keep the market data and throw everything else away.

### Filtering

The network carries all kinds of traffic. Forward a packet's **payload** (the bytes after the 42-byte header) only if it's:

- IPv4: `ethertype` is `0x0800`
- UDP: `ip_proto` is `17`
- addressed to the feed: `dst_port` equals the `port` input

Drop everything else, including the headers of the packets you keep.

### Ports

Write a module named `udp_filter`:

| Port        | Direction | Width | Meaning                                   |
|-------------|-----------|-------|-------------------------------------------|
| `clk`, `rst`, `in_valid`, `in_data`, `in_last` | input | | the Ethernet stream |
| `port`      | input     | 16    | the feed's UDP port                       |
| `out_valid`, `out_data`, `out_last` | output | 1, 8, 1 | the payload stream  |

The output is a stream too: `out_last` must be 1 on the last byte of each payload. By the time the first payload byte arrives (offset 42), the header fields are known, so you can decide right away. Forwarding each byte one cycle later (registered) is the simplest design.

Reuse your `header_parser`: instantiate it inside `udp_filter`.

### Tests

The tester checks the payloads that come out, in order. The timing of the output doesn't matter in this stage.

### Notes

- `hdr_valid` is 1 in the cycle after byte 41, and byte 42 can arrive in that very cycle. A register that you set when you see `hdr_valid` would be too late for it.
- `header_parser` doesn't tell you the position of the current byte, so `udp_filter` has to keep track of it too.
