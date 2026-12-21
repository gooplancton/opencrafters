In this stage, you'll stop sleeping in the kernel: your engine will **busy poll**.

### Why blocking costs latency

When a thread blocks in `recv`, `poll` or `epoll_wait`, the kernel puts it to sleep. When a packet arrives, the kernel has to wake it up and schedule it again: that's a context switch, and it can take from a few microseconds to much longer if the CPU went into a power-saving state.

Low-latency engines never sleep. Their hot thread spins in a loop, checking non-blocking sockets over and over:

```rust
socket.set_nonblocking(true)?;
loop {
    match socket.recv(&mut buf) {
        Ok(len) => handle(&buf[..len]),
        Err(e) if e.kind() == ErrorKind::WouldBlock => {}
        Err(e) => return Err(e),
    }
    // ... same for the order entry socket ...
    std::hint::spin_loop();
}
```

This burns a full CPU core even when nothing happens. That's the price of latency, and why the next stages dedicate a core to it.

### Tests

The tester sends 1000 packets, one per millisecond, and counts how many times your program's threads **voluntarily** gave up the CPU (`voluntary_ctxt_switches` in `/proc/<pid>/task/*/status`). A blocking engine switches at least once per packet. To pass, your program must switch at most 100 times.

### Notes

- Every thread counts, including a separate thread blocked reading execution reports if it gets woken up. The simplest design is a single thread polling both sockets.
- Run `grep ctxt /proc/<pid>/status` while your program runs to see the counters yourself.
