Welcome to the calculator challenge! In this stage, you'll make your program read a number from standard input and print it back.

### Reading input

Your program will receive a single line on standard input. In this stage, the line holds one number, such as `42`, `-2.5` or `1.23e-4`.

- If the line is a valid number, print it to standard output and exit with code `0`.
- Otherwise, exit with a non-zero code.

Numbers may have a leading `+` or `-` sign, a decimal point, leading zeros and an exponent. Anything else on the line (letters, symbols, or more than one number) is invalid.

### Tests

The tester will execute your program like this:

```bash
$ printf '42\n' | ./your_program.sh
42
```

The tester compares your output **numerically**, so `42`, `42.0` and `4.2e1` are all accepted. Here are some of the inputs it will try:

| Input     | Expected                |
|-----------|-------------------------|
| `-17`     | `-17`                   |
| `00123`   | `123`                   |
| `1.23e-4` | `0.000123`              |
| `123abc`  | a non-zero exit code    |
| `1 2 3`   | a non-zero exit code    |

### Notes

- Remember to strip the trailing newline from the line you read.
- {{language_name}}'s standard library can parse numbers for you: you don't need to write your own number parser.
