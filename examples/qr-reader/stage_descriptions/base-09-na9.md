Byte mode uses 8 bits for every character. In this stage, you'll add two modes that pack digits and capital letters into fewer bits.

### Numeric mode

The mode is `0001` and the character count is **10 bits** long. Every group of 3 digits is stored as a 10-bit number. If there are digits left at the end, 2 digits take 7 bits, and 1 digit takes 4 bits.

```
8675309

0001  0000000111  1101100011  1000010010  1001
mode  count=7     867         530         9
```

Keep the leading zeros in each group: `007` is stored as the number 7.

### Alphanumeric mode

The mode is `0010` and the character count is **9 bits** long. There are 45 characters, with these values:

| Characters  | Values   |
|-------------|----------|
| `0` to `9`  | 0 to 9   |
| `A` to `Z`  | 10 to 35 |
| space       | 36       |
| `$`         | 37       |
| `%`         | 38       |
| `*`         | 39       |
| `+`         | 40       |
| `-`         | 41       |
| `.`         | 42       |
| `/`         | 43       |
| `:`         | 44       |

Every pair of characters is stored as an 11-bit number: `45 * first + second`. If there's a character left at the end, it takes 6 bits.

```
HI 42

0010  000000101  01100001111    11001011000    000010
mode  count=5    45*17 + 18     45*36 + 4      2
                 = "HI"         = " 4"         = "2"
```

### Tests

The tester will run the `decode` command on version 1 symbols with numeric or alphanumeric text:

```bash
$ ./your_program.sh decode image.pgm
8675309
```

Alphanumeric text is random, so it can start or end with a space.

### Notes

- The count is the number of characters, not the number of groups.
