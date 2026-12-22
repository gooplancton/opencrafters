So far, you've ignored more than half of some symbols: the error correction codewords. In this stage, you'll use them to detect whether a block is damaged.

### A different kind of arithmetic

QR codes use **Reed-Solomon** codes. They're based on polynomials, whose coefficients are bytes. But with ordinary arithmetic, bytes overflow and divisions leave remainders. So the calculations are done in **GF(256)**, a set of 256 numbers with its own rules. It's a **finite field**: every result is again one of the 256 numbers, and every division (except by 0) comes out even.

- **Adding** and **subtracting** are both XOR.
- **Multiplying** by 2 is a shift to the left. If the result doesn't fit in 8 bits, XOR it with `0x11d`.

Starting from 1 and multiplying by 2 over and over gives every value from 1 to 255 once before it returns to 1:

```
1, 2, 4, 8, 16, 32, 64, 128, 29, 58, 116, 232, 205, ...
```

So every number except 0 is a power of 2. Store the powers in a table (`exp`), and the reverse in another one (`log`), and multiplying becomes adding:

```
a * b = exp[(log[a] + log[b]) % 255]           (or 0, if a or b is 0)
a / b = exp[(log[a] + 255 - log[b]) % 255]     (or 0, if a is 0)
```

### Syndromes

See a block (data **and** error correction codewords) as a polynomial. The first codeword is the coefficient of the highest power, and the last one is the constant term.

```
40 a4 86 ... 21 cc   ->   40·xⁿ⁻¹ + a4·xⁿ⁻² + 86·xⁿ⁻³ + ... + 21·x + cc
```

The encoder chose the error correction codewords so that this polynomial is **0** for x = 2⁰, 2¹, 2², and so on, one for each error correction codeword in the block. The values you get at these points are the **syndromes**. If they're all 0, the block is intact.

To evaluate a polynomial, use Horner's method: start with 0, and for each codeword multiply by x and add the codeword.

### Tests

The tester will run your program with the `syndromes` command, on symbols with one or more blocks. Some of them are damaged:

```bash
$ ./your_program.sh syndromes image.pgm
block 1: 56 14 fc a8 ff a8 eb 9b 1c d7
```

For every block, print the syndromes for 2⁰, 2¹, 2²... in hexadecimal with two lowercase digits, separated by spaces. There are as many as there are error correction codewords in a block.

### Notes

- `2⁰` is 1, so the first syndrome is simply the XOR of all codewords.
- A good first test is any symbol from the previous stages: all its syndromes should be 0.
