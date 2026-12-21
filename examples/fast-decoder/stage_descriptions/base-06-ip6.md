In this stage, you'll decode the IPv4 header inside Ethernet frames, and skip frames that don't carry IPv4.

### The IPv4 header

When the EtherType is `0x0800`, the Ethernet payload is an IPv4 packet:

| Offset | Size | Field            | Meaning                                            |
|--------|------|------------------|----------------------------------------------------|
| 0      | 1    | version / IHL    | high 4 bits: version (`4`); low 4 bits: header length in 32-bit words |
| 1      | 1    | DSCP / ECN       |                                                    |
| 2      | 2    | total length     | length of the IP packet (header + payload), in bytes |
| 4      | 2    | identification   |                                                    |
| 6      | 2    | flags / fragment offset |                                             |
| 8      | 1    | TTL              | time to live                                       |
| 9      | 1    | protocol         | `6` = TCP, `17` = UDP                              |
| 10     | 2    | header checksum  |                                                    |
| 12     | 4    | source address   |                                                    |
| 16     | 4    | destination address |                                                 |
| 20     | …    | options          | present when IHL > 5                               |

### Tests

The tester will run your program with the `ip` command:

```bash
$ ./your_program.sh ip capture.pcap
#1 10.20.30.40 -> 239.10.1.2 proto=17 ttl=64 len=74
#3 10.9.9.12 -> 10.9.9.200 proto=6 ttl=128 len=52
```

For each IPv4 packet print the record number, source and destination addresses (dotted decimal), protocol, TTL and total length. Skip records that aren't IPv4 (ARP, IPv6, …) without printing anything; record numbers still count them, which is why `#2` is missing above.

Captures may contain VLAN-tagged frames: the IPv4 packet starts after the tag.

### Notes

- Use the IHL field rather than assuming a 20-byte header: some packets in the captures carry IP options. That matters in the next stage, when you look for the data that follows the header.
