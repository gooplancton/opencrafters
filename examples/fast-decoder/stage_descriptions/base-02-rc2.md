In this stage, you'll walk through the packet records that follow the global header.

### Packet records

After the 24-byte global header, the file is a sequence of records until the end of the file. Each record is a 16-byte header followed by the captured bytes:

| Offset | Size     | Field      | Meaning                                       |
|--------|----------|------------|-----------------------------------------------|
| 0      | 4        | `ts_sec`   | timestamp, seconds since the Unix epoch       |
| 4      | 4        | `ts_usec`  | microseconds within that second               |
| 8      | 4        | `incl_len` | number of bytes captured (stored in the file) |
| 12     | 4        | `orig_len` | length of the packet on the wire              |
| 16     | incl_len | data       | the captured bytes                            |

The record header uses the byte order you detected from the magic number.

### Captured length vs. original length

A capture tool only saves the first `snaplen` bytes of each packet. When a packet is longer, `incl_len` is smaller than `orig_len`, and only `incl_len` bytes follow the header. Always advance by `incl_len` to find the next record.

### Tests

The tester will run your program with the `packets` command:

```bash
$ ./your_program.sh packets capture.pcap
#1 ts=1712345678.000123 caplen=86 len=86
#2 ts=1712345678.004871 caplen=64 len=142
```

Print one line per record, numbered from 1, with:

- `ts`: the seconds, a dot, and the microseconds **padded to 6 digits**
- `caplen`: the captured length (`incl_len`)
- `len`: the original length (`orig_len`)

Some captures will have a small `snaplen`, so some packets are truncated.

### Notes

- Record numbers (`#1`, `#2`, …) will identify packets for the rest of the challenge, so keep counting every record, even ones you later skip.
