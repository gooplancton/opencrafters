In this stage, you'll decode the **template identifier** that follows the presence map, and learn how FAST encodes unsigned integers.

### Unsigned integers

An unsigned integer is stop-bit encoded: concatenate the 7 data bits of each byte, most significant group first.

```
0x39       0x45       0xa3
0011 1001  0100 0101  1010 0011
 \_____/    \_____/    \_____/
 0111001    1000101    0100011   ->  0b011100110001010100011 = 942755
```

Small numbers take a single byte: `0x85` is 5.

### Template identifiers

The template identifier tells the decoder which template describes the rest of the message. It's the first field of every message, and it's controlled by the **first bit of the presence map**:

- bit = 1: the template identifier is in the stream, right after the presence map
- bit = 0: the message uses the same template as the previous message (you'll handle this in a later stage)

The first message of every packet always has this bit set.

### Tests

The tester will run your program with the `template` command:

```bash
$ ./your_program.sh template capture.pcap
#1 seq=48001 template=12
#2 seq=48002 template=350
```

For each feed packet, print the record number, sequence number and the template identifier of the first message.

### Notes

- Template identifiers in the captures go up to a few hundred, so some take two bytes.
- Watch out for overflow later: `uInt64` values can take up to 10 bytes.
