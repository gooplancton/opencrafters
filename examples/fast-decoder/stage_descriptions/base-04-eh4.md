In this stage, you'll decode the Ethernet header at the start of every captured packet.

### Ethernet frames

The capture's link type is `1`, so each record's data is an **Ethernet frame**. Its header is 14 bytes:

| Offset | Size | Field       | Meaning                                    |
|--------|------|-------------|--------------------------------------------|
| 0      | 6    | destination | MAC address the frame is sent to           |
| 6      | 6    | source      | MAC address of the sender                  |
| 12     | 2    | EtherType   | what the payload is (big-endian)           |
| 14     | …    | payload     |                                            |

Note that the destination comes **first**.

Common EtherTypes:

| EtherType | Payload |
|-----------|---------|
| `0x0800`  | IPv4    |
| `0x0806`  | ARP     |
| `0x86dd`  | IPv6    |

### Network byte order

Everything inside a packet is **big-endian** ("network byte order"), whatever the byte order of the pcap file. The pcap byte order only applies to the pcap headers.

### Tests

The tester will run your program with the `frames` command:

```bash
$ ./your_program.sh frames capture.pcap
#1 00:1b:21:3a:4f:10 -> 01:00:5e:0a:01:02 type=0x0800
#2 00:1b:21:3a:4f:10 -> ff:ff:ff:ff:ff:ff type=0x0806
```

For each record print the record number, the **source** MAC, `->`, the **destination** MAC (lowercase hex, colon-separated), and the EtherType as `0x` followed by 4 lowercase hex digits.

### Notes

- Destination MACs starting with `01:00:5e` are IPv4 multicast addresses: market data feeds are multicast, so you'll see many of them.
