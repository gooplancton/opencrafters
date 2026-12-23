In this stage, you'll decode complete messages for the first time, turning bytes back into FIX fields.

### Decoding a message

The first message starts right after the packet's 4-byte sequence number. You decode it by walking its template:

1. Read the presence map.
2. Read the template identifier (first PMAP bit) and look up the template.
3. For each field of the template, in order, read its value from the stream.

In this stage every field is mandatory and has no operator, so each one is simply the next value in the stream. Each packet holds one message.

### Integers

- `uInt32` and `uInt64` are unsigned integers, as in the previous stages.
- `int32` and `int64` are **signed** integers: the data bits form a two's complement number. The sign comes from the first data bit (bit `0x40` of the first byte): if it's set, the number is negative.

```
0x46       0x3a       0xdd
1000110    0111010    1011101   -> two's complement, sign bit 1: -942755
```

A common way to decode: start from `-1` if `0x40` is set in the first byte (else `0`), then for every byte shift left by 7 and OR in its data bits.

Note that a positive number whose first data bit would be 1 needs an extra leading byte: `64` is `0x00 0xc0`.

### ASCII strings

A `string` is stop-bit encoded too: each byte is one ASCII character, and the last character has its high bit set. `ESZ5` is `45 53 5a b5`. The empty string is the single byte `0x80`.

### Tests

The tester will run your program with the `decode` command:

```bash
$ ./your_program.sh decode templates.xml capture.pcap
#1.1 template=12 34=48001|52=1712345678123|55=ESZ5|274=-3
#2.1 template=350 34=48002|75=20250117|207=XCME
```

For each message, print `#<record number>.<message number in the packet>`, `template=<id>`, and then its fields as FIX `tag=value` pairs joined by `|`, in template order. Integers are printed in decimal.

### Notes

- Use 64-bit integers (or wider) throughout: `uInt64` values use the full range.
