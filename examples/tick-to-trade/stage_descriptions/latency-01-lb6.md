Your engine trades correctly. Now let's make it fast. In this stage, you'll meet a **latency budget**.

### Tick-to-trade latency

Tick-to-trade latency is the time from a market data packet reaching your machine to your order leaving it. Two engines seeing the same opportunity race for it, and the faster one wins.

Averages hide the slow cases that matter, so latency is reported as **percentiles**: p50 (the median), p99 (1 in 100 orders is slower), p99.9.

### Tests

The tester first measures this machine's own UDP-to-TCP round trip with a minimal echo thread. That makes the budget fair on slow machines and in VMs. Then it sends 3000 packets, one every 200µs, each triggering one order, and measures the time from sending each packet to receiving its order.

```
[tester::#LB6] Baseline: p50 18.2µs p99 41.0µs
[tester::#LB6] Tick-to-order latency: p50 21.8µs p99 65.3µs p99.9 961.1µs max 1338.9µs
```

To pass, your median must be within the larger of 5× the baseline median and 150µs, and your p99 within the larger of 10× the baseline p99 and 1.5ms.

### Notes

The usual suspects for slow engines:

- **Sleeping or polling with timeouts**: `thread::sleep` or a `poll` timeout adds its full duration to every order.
- **Logging on the hot path**: writing to stdout is a system call, and may block.
- **Allocating per message**: `format!`, `Vec::new` and boxing all go through the allocator.
- **Nagle's algorithm**: TCP may hold back small writes to batch them. Set `TCP_NODELAY` on the order socket. On loopback the effect is small, but across a real network it can add milliseconds.
