In this stage, you'll wire your modules into a complete feed handler: raw network bytes in, orders out.

```
Ethernet --> udp_filter --> payload --+--> seq_tracker --> stale?
                                      |
                                      +--> msg_parser --> (drop if stale) --> signal_gen --> orders
```

### Stale packets

Feeds are sent twice, on two networks (A and B), so that a packet lost on one arrives on the other. Your handler sees duplicates, and must act on each packet only once. Keep the highest sequence number accepted so far: when a packet's `seq` isn't higher, drop all of its messages. The sequence number arrives in the first 8 payload bytes, before any message, so you know in time.

`gap` from your `seq_tracker` answers a different question. It's also 1 when packets are missing, and the packet after a gap is new, so its messages count.

### Ports

Write a module named `feed_handler`:

| Port | Direction | Width | Meaning |
|------|-----------|-------|---------|
| `clk`, `rst`, `in_valid`, `in_data`, `in_last` | input | | the Ethernet stream |
| `port` | input | 16 | the feed's UDP port |
| `min_edge` | input | 16 | |
| `order_valid`, `order_side`, `order_symbol`, `order_price`, `order_qty` | output | | as in the previous stage |

### The latency budget

Each order must come at most **6 cycles** after the last byte of its quote enters your design. That rules out waiting for the end of the packet: your handler must work **cut-through**, acting on each message as soon as its last byte has arrived.

### Tests

The tester sends a market data feed with duplicates and unrelated traffic, and checks every order and its latency.
