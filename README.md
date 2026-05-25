# OpenCrafters

An open source alternative to CodeCrafters. Users design and share coding challenges; players work through them using the `opencrafters` CLI.

## How it works

A challenge is a directory containing an `opencrafters.yml` file. The file describes the challenge metadata, which programming languages are supported, and the sequence of steps the player must complete. Each step has a shell script that tests the player's solution.

The CLI reads the challenge config and a per-player `progression.yml` file that tracks which step the player is on and which language they are using.

---

## Defining a challenge

### Directory layout

```
my-challenge/
├── opencrafters.yml
├── .opencrafters/
│   ├── progression.yml          # created automatically on first run
│   └── tests/
│       ├── step-one.sh
│       └── step-two.sh
├── python/
│   └── solution.py              # player's solution (any structure)
└── javascript/
    └── solution.js
```

### `opencrafters.yml`

```yaml
name: "Build your own calculator"
description: "Build a terminal based calculator that can perform basic arithmetic."
author: "gooplancton"                          # optional
progression: ".opencrafters/progression.yml"  # optional, this is the default

languages:
  python:
    executable: python/solution.py            # path to the executable, relative to this file
  javascript:
    executable: javascript/solution.js
  rust:
    build: "cd rust && cargo build --release" # optional build command, run before tests
    executable: rust/target/release/solution

steps:
  - id: parse-numbers
    name: "Parse numbers from stdin"
    description: |
      Read a line from stdin. If it can be parsed as a single number,
      print it back to stdout; otherwise exit with a non-zero status code.
    difficulty: 1   # 1 (very easy) to 5 (very hard)
    hints:
      - Remember to strip any trailing newline or CRLF from the line you read.
    test: ".opencrafters/tests/parse-numbers.sh"

  - id: add-numbers
    name: "Add two numbers"
    # ...
```

### Writing a test script

Test scripts are plain bash scripts. The CLI sets the `PROGRAM` environment variable to the absolute path of the player's executable before running the script. The script should exit `0` on full success and non-zero if any test cases fail.

```bash
#!/bin/bash

pass=0; fail=0

check() {
  local desc="$1" input="$2" want_exit="$3" want_output="$4"
  output=$(printf '%s' "$input" | $PROGRAM 2>&1)
  got_exit=$?
  if [ $got_exit -ne $want_exit ]; then
    echo "FAIL $desc (exit $got_exit, want $want_exit)"; ((fail++)); return
  fi
  if [ -n "$want_output" ] && [[ "$output" != *"$want_output"* ]]; then
    echo "FAIL $desc (output: '$output', want: '$want_output')"; ((fail++)); return
  fi
  echo "PASS $desc"; ((pass++))
}

check "positive integer"  "42"    0 "42"
check "invalid input"     "hello" 1 ""

echo "Results: $pass passed, $fail failed"
[ $fail -eq 0 ]
```

For interpreted languages (Python, JavaScript, etc.) the solution file must have an executable shebang line, e.g. `#!/usr/bin/env python3`, and the file permission must be set to executable (`chmod +x solution.py`).

### `progression.yml`

This file is created automatically when a player first runs the CLI. You can ship a starter version with your challenge:

```yaml
preferredLanguage: python
currentStep: parse-numbers
progress:
  parse-numbers: 0
  add-numbers: 0
```

`progress` values: `0` = not completed, `1` = completed.

---

## Building the CLI

**Prerequisites:** Go 1.22+

```bash
git clone https://github.com/gooplancton/opencrafters
cd opencrafters
go build -o opencrafters ./cmd/
```

Optionally move the binary somewhere on your `$PATH`:

```bash
mv opencrafters /usr/local/bin/
```

---

## Using the CLI

All commands must be run from inside a challenge directory (or any subdirectory). The CLI walks up the directory tree to find `opencrafters.yml`.

### `test`

Run the tests for the current step. Advances to the next step automatically on success.

```
opencrafters test [--step <step-id>] [--language <lang>]
```

```
$ opencrafters test
Testing step: Parse numbers from stdin  [language: python]

=========================================
Testing number parser program
=========================================
Testing: Positive integer ... PASSED
Testing: Negative integer ... PASSED
...
Results: 21 passed, 0 failed
=========================================

Step complete! Next up: Add two numbers
```

| Flag | Description |
|---|---|
| `--step` | Override which step to test (defaults to current step) |
| `--language` | Override which language to use (defaults to preferred language) |

### `info`

Display a step's description and hints.

```
opencrafters info [--step <step-id>]
```

```
$ opencrafters info --step parse-numbers
=== Parse numbers from stdin ===
Difficulty: ★☆☆☆☆ (1/5)

Read a line from stdin. If it can be parsed as a single number,
print it back to stdout; otherwise exit with a non-zero status code.

Hints:
  1. Remember to strip any trailing newline or CRLF from the line you read.
```

Omitting `--step` shows the current step.

### `set-language`

Set the preferred language. Validated against the languages defined in `opencrafters.yml`.

```
opencrafters set-language <language>
```

```
$ opencrafters set-language rust
Preferred language set to "rust"
```
