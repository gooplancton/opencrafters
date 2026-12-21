In this stage, you'll evaluate expressions with any number of operators, respecting operator precedence.

### Precedence

`*` and `/` bind tighter than `+` and `-`, and operators of the same precedence are evaluated left to right:

| Input               | Expected |
|---------------------|----------|
| `2 + 3 * 4`         | `14`     |
| `10 - 3 - 2`        | `5`      |
| `100 / 5 / 4`       | `5`      |
| `1 + 2 * 3 - 4 / 2` | `5`      |

Invalid expressions (`1 + 2 +`, `1 + * 2`) and division by zero anywhere in the expression must exit with a non-zero code.

### Tests

The tester will execute your program like this:

```bash
$ printf '2 * 3 + 4 * 5\n' | ./your_program.sh
26
```

### Notes

There are two common approaches:

- **Two passes**: first apply every `*` and `/` from left to right, then apply `+` and `-`.
- **Recursive descent**: write one function per precedence level (`expression` handles `+`/`-` and calls `term`, which handles `*`/`/` and calls `number`). This approach will make the next stages much easier.
