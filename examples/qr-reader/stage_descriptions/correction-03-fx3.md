You know where the errors are. In this stage, you'll fix them, and read damaged symbols.

### Error values

For every error you need the value that was added to the codeword. Add (XOR) it again and the codeword is repaired.

**Forney's algorithm** calculates these values from the syndromes and the error locator polynomial. First, calculate the error evaluator polynomial. S(x) is the polynomial with the syndromes as coefficients, S₀ + S₁·x + S₂·x² and so on. Only keep the terms below xᵛ, for `v` errors:

```
Ω(x) = S(x)·Λ(x)   (mod xᵛ)
```

Then, for an error at the location X = 2ᵖ:

```
Y = X · Ω(X⁻¹) / Λ'(X⁻¹)
```

Λ' is the derivative of Λ. In GF(256), adding a number to itself gives 0, so the terms with an even power disappear and the others lose one power:

```
Λ(x)  = 1 + Λ₁·x + Λ₂·x² + Λ₃·x³ + Λ₄·x⁴ + ...
Λ'(x) =     Λ₁           + Λ₃·x²           + ...
```

### When it can't be fixed

A block with `e` error correction codewords can have at most `e / 2` errors. With more, there's no solution, or a wrong one. A reader must not print nonsense, so check the result. Decoding has failed if:

- Λ has a degree higher than `e / 2`, or
- the number of roots you found isn't the degree of Λ, or
- the syndromes of the repaired block aren't all 0.

### Tests

The tester will run the `decode` command on three kinds of symbols:

- symbols with random errors, in as many codewords as can be repaired
- symbols with a stain that covers a part of the data
- a symbol that's damaged beyond repair

```bash
$ ./your_program.sh decode stained.pgm
https://garden/coffee
```

For the last kind, your program must exit with a non-zero status code.

### Notes

- Repair each block separately, **before** you decode the segments.
- Only data modules are damaged. The finder patterns, timing patterns and format information are intact.
- The first syndrome (S₀) belongs to 2⁰. Some texts about Reed-Solomon start at 2¹ instead, and their version of Forney's formula doesn't have the factor X.
