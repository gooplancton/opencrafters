In this stage, you'll add support for parentheses.

### Grouping

A parenthesized sub-expression is evaluated first, and parentheses can be nested to any depth:

| Input                 | Expected |
|-----------------------|----------|
| `(2 + 3) * 4`         | `20`     |
| `10 / (2 + 3)`        | `2`      |
| `2 * (3 + (4 * 5))`   | `46`     |
| `(7)`                 | `7`      |

Parentheses don't need to be separated from what they enclose by spaces: `(2 + 3)` is valid.

Exit with a non-zero code for unbalanced parentheses (`(2 + 3`, `2 + 3)`) and for empty ones (`2 * ()`).

### Tests

```bash
$ printf '(10 - 4) / (1 + 2)\n' | ./your_program.sh
2
```

### Notes

- You'll need a tokenizer that splits `(2` into `(` and `2`. The tests of earlier stages still run: a sign or an exponent can be part of a number, as in `-5 + 3` and `1.23e-4`. Operators still have spaces around them.
- With a recursive descent parser, a parenthesized expression is just another kind of operand: when you see `(`, parse a full expression and expect a `)`.
