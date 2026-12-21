In this stage, you'll decode the first thing in every FAST message: its **presence map**. To do that, you'll learn FAST's basic building block, **stop-bit encoding**.

### FAST in one paragraph

FAST (FIX Adapted for STreaming) compresses FIX messages for high-volume feeds. Instead of `tag=value` text, a message is a sequence of binary field values in an order defined by a **template**. Fields don't carry tags or lengths: the template says what comes next. Tricks like omitting values the receiver can predict make messages very small. You'll build up to all of this over the next stages.

### Stop-bit encoding

FAST fields don't have a fixed size. Each byte carries **7 data bits**, and its high bit (`0x80`), the **stop bit**, is set on the **last** byte of the field:

```
1 0 1 1 0 0 1 1
^ \___________/
|  7 data bits
|
stop bit: set, so this is the last byte of the field
```

So to read a field, read bytes until you find one with the high bit set.

### Presence maps

Every FAST message starts with a **presence map** (PMAP): a stop-bit encoded bit field. Its data bits, read from the most significant bit of the first byte onwards, are flags that later fields use to say "I'm present in the stream" or "use the value you can predict".

For example, the presence map bytes `40 81` (`0b0100_0000 0b1000_0001`) have the data bits `1000000` and `0000001`, so the map is `10000000000001`.

### Tests

The tester will run your program with the `pmap` command:

```bash
$ ./your_program.sh pmap capture.pcap
#1 seq=48001 pmap=1100000
#2 seq=48002 pmap=11010000100000
```

For each feed packet, print the record number, the sequence number, and the presence map of the **first** message in the packet (right after the 4-byte sequence number) as a string of `0`s and `1`s: all 7 data bits of every PMAP byte, in order.

### Notes

- An encoder may drop trailing PMAP bytes whose bits would all be 0. Print only the bits that are actually in the packet.
