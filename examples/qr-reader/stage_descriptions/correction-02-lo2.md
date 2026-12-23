In this stage, you'll find out which codewords are wrong. All you have are the syndromes.

### What the syndromes tell you

A damaged block is the original plus an error polynomial, and the original is 0 at all the points you evaluated. So the syndromes only depend on the errors. If a block has errors with the values Y₁, Y₂... in the codewords that belong to the powers p₁, p₂..., then:

```
Sᵢ = Y₁·X₁ⁱ + Y₂·X₂ⁱ + ...     where Xₖ = 2^pₖ
```

The last codeword of the block belongs to the power 0, the one before that to 1, and so on. The task is to find the locations Xₖ. A block with `e` error correction codewords has `e` syndromes, S₀ to Sₑ₋₁. That's enough to find up to `e / 2` errors.

### The error locator polynomial

The trick is to look for a polynomial that has a **root** for every error, a value of x for which it's 0. Here, the roots are 1/X₁, 1/X₂ and so on:

```
Λ(x) = (1 - X₁·x)(1 - X₂·x)... = 1 + Λ₁·x + Λ₂·x² + ...
```

Its coefficients link each syndrome to the ones before it:

```
Sᵢ = Λ₁·Sᵢ₋₁ + Λ₂·Sᵢ₋₂ + ... + Λᵥ·Sᵢ₋ᵥ     (for v errors)
```

The **Berlekamp-Massey algorithm** finds the shortest Λ for which this holds. It goes through the syndromes one by one. When the current Λ predicts the next one wrong, it corrects Λ with an older version of itself:

```
Λ = 1, B = 1, L = 0, m = 1, b = 1
for each i from 0 up to and including e-1:
    d = Sᵢ + Λ₁·Sᵢ₋₁ + ... + Λ_L·Sᵢ₋_L        # how far off is the prediction?
    if d == 0:
        m += 1
    else if 2·L <= i:
        T = Λ
        Λ = Λ - (d / b)·xᵐ·B
        L = i + 1 - L, B = T, b = d, m = 1
    else:
        Λ = Λ - (d / b)·xᵐ·B
        m += 1
```

`L` is the number of errors found so far. `B` is the Λ from before the last time `L` grew, `b` is how far off its prediction was, and `m` counts the steps since then. All the arithmetic is in GF(256), so `-` is XOR.

### Finding the roots

There are only a few possible positions, so try them all (this is called a **Chien search**). The codeword that belongs to the power `p` is wrong if Λ(2⁻ᵖ) = 0. Note that 2⁻ᵖ is the same as 2²⁵⁵⁻ᵖ.

### Tests

The tester will run your program with the `errors` command:

```bash
$ ./your_program.sh errors image.pgm
block 1: 3 20
block 2: none
```

For every block, print the positions of the wrong codewords in ascending order, or `none`. The **first** codeword of the block has position 0, and the error correction codewords count too: they can also be wrong.

### Notes

- Start with one error. In that case S₁ / S₀ is X₁, so you can check your result by hand.
- Position `i` in a block of `n` codewords (data and error correction together) belongs to the power `n - 1 - i`.
- There are other algorithms for this, such as Peterson's (which solves a system of linear equations) and the extended Euclidean algorithm. Use whichever you like.
