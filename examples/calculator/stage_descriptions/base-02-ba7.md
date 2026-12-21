In this stage, you'll evaluate an expression with exactly one operator.

### Expressions

The line on standard input now holds an expression of the form `<number> <operator> <number>`, where the operator is one of `+`, `-`, `*` or `/`, separated by spaces. For example:

```bash
$ printf '7 / 2\n' | ./your_program.sh
3.5
```

Print the result and exit with code `0`.

Exit with a non-zero code if:

- an operand is missing or isn't a number (`3 +`, `abc + 1`)
- the operator isn't one of the four above (`3 % 4`)
- the expression divides by zero (`10 / 0`)
- the line is empty

### Tests

The tester will run expressions like these:

| Input       | Expected             |
|-------------|----------------------|
| `3 + 4`     | `7`                  |
| `-5 + 3`    | `-2`                 |
| `2.5 * 4`   | `10`                 |
| `1 / 4`     | `0.25`               |
| `10 / 0`    | a non-zero exit code |

The tester also re-runs the tests from previous stages, so plain numbers must keep working.

### Notes

- Splitting the line on whitespace should give you exactly three tokens.
- Check whether the divisor is zero before dividing.
