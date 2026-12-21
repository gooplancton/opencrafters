You've reached the market data! In this stage, you'll read the header of each **feed packet**: its sequence number.

### Feed packets

Every UDP datagram in the captures from now on is a packet of a FAST market data feed. Like most real feeds (CME's MDP 3.0 FAST feeds used the same layout), each packet starts with a small preamble before the FAST-encoded messages:

| Offset | Size | Field           | Meaning                              |
|--------|------|-----------------|--------------------------------------|
| 0      | 4    | sequence number | big-endian, increases by 1 per packet |
| 4      | …    | messages        | one or more FAST messages            |

### Why sequence numbers?

UDP doesn't guarantee delivery or ordering. Feed handlers watch the sequence number to notice lost packets (a **gap**), so they can recover the missing data from a replay or snapshot channel.

### Tests

The tester will run your program with the `seq` command:

```bash
$ ./your_program.sh seq capture.pcap
#1 seq=48001
#2 seq=48002
gap: expected 48003, got 48006
#4 seq=48006
#5 seq=48007
```

For each feed packet, print the record number and its sequence number. When a packet's sequence number isn't exactly one more than the previous packet's, print a `gap: expected <previous + 1>, got <sequence number>` line before it. This also covers duplicates (`gap: expected 48008, got 48007`).

### Notes

- Captures still contain other traffic (TCP, ARP, IPv6): only UDP datagrams are feed packets.
