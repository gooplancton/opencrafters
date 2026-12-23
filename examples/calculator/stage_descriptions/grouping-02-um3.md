In this stage, you'll add support for unary minus: a `-` that negates the value after it, rather than subtracting.

### Negation

A unary minus appears wherever an operand is expected (at the start of the expression, after an operator or after `(`) and is written directly before its operand, with no space in between:

| Input           | Expected             |
|-----------------|----------------------|
| `-(2 + 3)`      | `-5`                 |
| `2 * -(3 + 1)`  | `-8`                 |
| `3 - -2`        | `5`                  |
| `-(-(4))`       | `4`                  |
| `1 - - 2`       | a non-zero exit code |
| `3 + -`         | a non-zero exit code |

### Tests

```bash
$ printf '2 * -(3 + 1)\n' | ./your_program.sh
-8
```

### Notes

- In a recursive descent parser, handle negation in a `unary` rule that sits between `term` and the rule for numbers and parentheses.
- `3 - -2` is valid but `1 - - 2` isn't, and only a space makes the difference. A parser that works on a list of tokens can't see spaces: which part of your program can, and how could it tell the parser?
- Unary minus binds tighter than `*` and `/`: `-2 * 3` is `(-2) * 3`.
