In this stage, you'll extract the header fields that tell you whether a packet is market data.

### The headers

A market data packet is wrapped three times, and each layer adds its own header:

- **Ethernet** carries it between two devices on the same network.
- **IPv4** carries it between two computers, even across several networks.
- **UDP** delivers it to the right program on that computer, identified by a number called the **port**.

Together, that's 42 bytes of headers before the actual data, the **payload**. Real feeds use a fixed layout (no VLAN tags, no IP options), so every field is at a **fixed offset** from the start of the packet:

| Offset | Size | Field                | Notes                          |
|--------|------|----------------------|--------------------------------|
| 0      | 6    | destination address  | a hardware ("MAC") address     |
| 6      | 6    | source address       | also a MAC address             |
| 12     | 2    | EtherType            | `0x0800` for IPv4              |
| 14     | 9    | IPv4: version, length, ID, flags, TTL |              |
| 23     | 1    | IPv4 protocol        | `17` for UDP                   |
| 24     | 10   | IPv4: checksum, addresses |                           |
| 34     | 2    | UDP source port      |                                |
| 36     | 2    | UDP destination port |                                |
| 38     | 2    | UDP length           | header (8) + payload           |
| 40     | 2    | UDP checksum         |                                |
| 42     | …    | payload              |                                |

Network headers are **big-endian**: the first byte of a 2-byte field is the high byte.

### Ports

Write a module named `header_parser`:

| Port        | Direction | Width | Meaning                                    |
|-------------|-----------|-------|--------------------------------------------|
| `clk`, `rst`, `in_valid`, `in_data`, `in_last` | input | | as in stage 1 |
| `hdr_valid` | output    | 1     | 1 for one cycle: the header has been read  |
| `ethertype` | output    | 16    |                                            |
| `ip_proto`  | output    | 8     |                                            |
| `dst_port`  | output    | 16    |                                            |
| `udp_len`   | output    | 16    |                                            |

Keep a counter of the byte's position in its packet (back to 0 after `in_last`), and capture each byte into its field at the right position. `hdr_valid` must be 1 in the cycle **after** the byte at offset 41 is received, and the fields must be correct then.

Do this for every packet, whatever its type. In a packet that isn't UDP, the bytes at these offsets mean something else, but it's not this module's job to judge that.

{{#language_is_systemverilog}}
A `case` on the position works well: `12: ethertype[15:8] <= in_data;`.
{{/language_is_systemverilog}}
{{#language_is_spade}}
For a big-endian field, shift each byte in at the bottom: `trunc(field.concat(in_data))`.
{{/language_is_spade}}

### Tests

The tester sends a mix of packets (UDP, TCP, ARP) and checks `hdr_valid` and the fields for each one.
