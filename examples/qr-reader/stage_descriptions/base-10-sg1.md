In this stage, you'll decode messages that use more than one mode.

### More than one segment

An encoder can switch modes at any point. For the text `Ticket 0123456789`, it's shorter to store `Ticket ` in byte mode and the digits in numeric mode. The segments follow each other directly, without any padding:

```
0100  00000111  ...     0001  0000001010  ...     0000
byte  count=7  "Ticket "  numeric  count=10  "0123456789"  terminator
```

After each segment, read the next mode. The text is the content of all segments together. The message ends at:

- the terminator, `0000`, or
- the end of the data, when **fewer than 4 bits are left**. The terminator is cut short, or left out, when the symbol is full.

### Tests

The tester will run the `decode` command on version 1 symbols with up to 3 segments in different modes:

```bash
$ ./your_program.sh decode image.pgm
Ticket 0123456789
```

Some of them are completely full.

### Notes

- Only look at the data codewords. If you continue into the error correction codewords, a full symbol seems to have more segments.
- The standard has more modes, such as Kanji. The tester doesn't use them.
