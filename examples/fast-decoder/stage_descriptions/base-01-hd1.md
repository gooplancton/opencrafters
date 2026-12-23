Welcome to the FAST decoder challenge! Over the next stages you'll peel a market data capture apart layer by layer, from the file format down to individual FIX fields:

```
pcap record -> Ethernet frame -> IPv4 packet -> UDP datagram -> feed packet -> FAST messages -> FIX fields
```

**Market data** is the stream of prices and trades that an exchange sends to everyone who follows its markets. **FIX** (Financial Information eXchange) is the standard message format in finance. A FIX message is a list of `tag=value` pairs, and every numeric tag has a fixed meaning. For example, `55=ESZ5|270=4501.25` says that the symbol (tag 55) is `ESZ5` and the price (tag 270) is 4501.25. FAST is a compact binary encoding of these messages.

In this stage, you'll start at the outermost layer: the header of a **pcap** capture file.

### The pcap format

A `.pcap` file, as written by `tcpdump` or Wireshark, starts with a 24-byte **global header**, followed by one record per captured packet:

| Offset | Size | Field           | Meaning                                         |
|--------|------|-----------------|-------------------------------------------------|
| 0      | 4    | `magic_number`  | `0xa1b2c3d4`, also tells you the byte order     |
| 4      | 2    | `version_major` | always `2`                                      |
| 6      | 2    | `version_minor` | always `4`                                      |
| 8      | 4    | `thiszone`      | unused, `0`                                     |
| 12     | 4    | `sigfigs`       | unused, `0`                                     |
| 16     | 4    | `snaplen`       | maximum number of bytes captured per packet     |
| 20     | 4    | `network`       | link type: `1` means Ethernet                   |

### Byte order

pcap files are written in the byte order of the machine that captured them, and the magic number is how you tell which one was used. Read the first four bytes:

- `d4 c3 b2 a1`: the file is **little-endian** (`0xa1b2c3d4` written least significant byte first)
- `a1 b2 c3 d4`: the file is **big-endian**

Every other multi-byte field in the file (including the record headers you'll meet in the next stage) uses that same byte order.

### Tests

The tester will run your program with the `header` command:

```bash
$ ./your_program.sh header capture.pcap
byte order: little-endian
version: 2.4
snaplen: 65535
link type: 1
```

It will try both little-endian and big-endian captures. When the file doesn't start with a pcap magic number, your program must exit with a non-zero status code.

### Notes

- Read the whole file into memory: captures in this challenge are small.
- The tester leaves the files it generates in `$TMPDIR/opencrafters-fast-decoder/<stage>/`. You can open the captures in [Wireshark](https://www.wireshark.org/) or inspect them with `xxd`.
