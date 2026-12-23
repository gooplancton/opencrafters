In this final stage, you'll close the loop: network bytes in, order bytes out.

```
Ethernet --> feed_handler --> order_encoder --> order messages
```

### Wire-to-wire latency

The number that matters in trading is **wire-to-wire latency**: from the last byte of the market data arriving to the first byte of the order leaving. Your `tick_to_trade` module must start sending each order at most **8 cycles** after the last byte of its quote.

At 250 MHz, a typical clock for this kind of design, 8 cycles is 32 nanoseconds. A well-tuned software engine takes microseconds.

### Ports

Write a module named `tick_to_trade`:

| Port | Direction | Width | Meaning |
|------|-----------|-------|---------|
| `clk`, `rst`, `in_valid`, `in_data`, `in_last` | input | | the Ethernet stream |
| `port` | input | 16 | the feed's UDP port |
| `min_edge` | input | 16 | |
| `out_valid`, `out_data`, `out_last` | output | | order messages |

### Tests

The tester sends a full market data feed and checks each order message and its latency, and reports your design's wire-to-wire latency in cycles.

Congratulations: you've built the core of an FPGA trading system! From here, real systems add a TCP stack for order entry, risk checks in hardware, and 64-bit-wide datapaths to keep up with 10 Gb/s networks.
