In this stage, you'll extract the payload of every UDP datagram. That payload is where the market data lives.

### The UDP header

When the IPv4 protocol is `17`, the IP payload is a UDP datagram with an 8-byte header:

| Offset | Size | Field            |
|--------|------|------------------|
| 0      | 2    | source port      |
| 2      | 2    | destination port |
| 4      | 2    | length (header + data) |
| 6      | 2    | checksum         |
| 8      | …    | data             |

### Finding the exact payload

Two details make this trickier than it looks:

1. **IP options.** The UDP header starts `IHL × 4` bytes into the IP packet, not always 20.
2. **Ethernet padding.** Ethernet frames are at least 60 bytes long. A frame carrying a tiny datagram is padded with zeros at the end. Those zeros are not part of the datagram: use the UDP length field (or the IP total length) to know where the data ends.

### Tests

The tester will run your program with the `udp` command:

```bash
$ ./your_program.sh udp capture.pcap
#1 10.20.30.40:41000 -> 239.10.1.2:30001 len=3 data=fc66fe
#2 10.20.30.40:41000 -> 239.10.1.2:30001 len=12 data=0001e2410a8b9ce1f00283ff
```

For each UDP datagram print the record number, `source:port -> destination:port`, the payload length, and the payload as lowercase hex. Skip records that aren't UDP over IPv4 (including TCP packets).

### Notes

- From the next stage on, every UDP datagram in a capture is a market data packet. Consider turning "give me every UDP payload with its record number" into a reusable function.
