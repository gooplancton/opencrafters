In this stage, you'll measure your own latency the way trading firms do: from the moment the **kernel** received each packet.

### Kernel timestamps

Taking a timestamp after `recv` returns tells you when your code got the packet, not when it arrived. Linux can record the arrival time for you: enable the `SO_TIMESTAMPNS` socket option, then receive with `recvmsg`. Each packet comes with a control message (`SCM_TIMESTAMPNS`) holding a `struct timespec` with the kernel's receive time, on the `CLOCK_REALTIME` clock. (Network cards with hardware timestamping can go further, with `SO_TIMESTAMPING`.)

In Rust, `std` doesn't expose control messages, so use the `libc` crate (already in your `Cargo.toml`): `setsockopt`, `recvmsg`, and the `CMSG_FIRSTHDR`, `CMSG_NXTHDR` and `CMSG_DATA` helpers.

`recvmsg` takes a `msghdr` struct, which describes two buffers of yours:

- `msg_iov` points to an `iovec`: the address and the length of the buffer for the packet itself. (It could be a list of several, but you need only one, so `msg_iovlen` is 1.)
- `msg_control` points to the buffer for control messages, and `msg_controllen` is its size in bytes. 128 bytes are plenty, but the buffer must be aligned to 8 bytes, as an array of `u64` is.

Afterwards, the helpers let you walk through the control messages. Yours has the level `SOL_SOCKET` and the type `SCM_TIMESTAMPNS`. The kernel overwrites `msg_controllen` with the number of bytes it used, so set it again before every call.

### Tests

Fill the order's `rx_time` field with the kernel receive time of the packet that triggered it, in nanoseconds since the epoch. The tester checks that it's set and falls between the moment it sent the packet and the moment it received your order, and reports how long your engine took from the kernel to the exchange:

```
[tester::#KT8] Time from the kernel receiving a packet to the order reaching the exchange: p50 25.7µs p99 94.6µs
```

### Notes

- `SO_TIMESTAMPNS` and `SCM_TIMESTAMPNS` are Linux-specific: guard them with `#[cfg(target_os = "linux")]` if you also build on macOS.
- The tester can only check that `rx_time` is plausible. A timestamp taken in user space right after `recv` would also pass, but it would hide exactly the delay you want to measure.
