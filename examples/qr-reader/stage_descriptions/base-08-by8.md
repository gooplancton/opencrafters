In this stage, you'll finally read some text.

### Data and error correction

Only the first codewords contain data. The others are for error correction, and you can ignore them for now. For a version 1 symbol:

| Level | Codewords | Data codewords |
|-------|-----------|----------------|
| `L`   | 26        | 19             |
| `M`   | 26        | 16             |
| `Q`   | 26        | 13             |
| `H`   | 26        | 9              |

### Segments

Treat the data codewords as one long string of bits. It starts with a **segment**:

| Field           | Size    | Meaning                                  |
|-----------------|---------|------------------------------------------|
| mode            | 4 bits  | `0100` means byte mode                   |
| character count | 8 bits  | the number of bytes that follow          |
| data            | 8 bits each | the bytes of the text                |

After the text comes a **terminator**, `0000`. The rest is filled up with zeros to complete the byte, and then with `ec` and `11` in turns.

For example, these are the first codewords from the previous stage:

```
40       a4       86       56       ...
01000000 10100100 10000110 01010110 ...

0100 00001010 01001000 01100101 ...
mode count=10 'H'      'e'
```

Because the mode is only 4 bits long, the text isn't aligned to the codewords.

### Tests

The tester will run your program with the `decode` command, on version 1 symbols:

```bash
$ ./your_program.sh decode image.pgm
Hello, QR!
```

Print the text, followed by a newline. Text is encoded in UTF-8, and some messages contain characters that aren't ASCII.

### Notes

- The count is the number of **bytes**, not characters. Write the bytes to standard output as they are, or decode them all at once.
- Write a small bit reader that can take any number of bits. The next stages use fields of many sizes.
