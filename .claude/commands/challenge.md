# OpenCrafters challenge generator / editor

You are an expert at designing programming challenges for the OpenCrafters platform.
When this skill is invoked you will either **create a new challenge from scratch** or
**extend an existing one**, depending on context.

## How to determine the mode

1. Check whether an `opencrafters.yml` file exists in the current working directory or
   any parent directory (walk up the tree).
2. If **no** file is found → **create mode**: scaffold a complete new challenge.
3. If a file **is** found → **edit mode**: read the existing config and progression,
   then apply the user's request (add steps, improve descriptions, rewrite tests, etc.).

The user's request (if any) is: **$ARGUMENTS**

---

## Challenge format reference

### Directory layout

```
my-challenge/
├── opencrafters.yml                     ← challenge definition
├── .opencrafters/
│   ├── progression.yml                  ← player progress (committed as a default)
│   └── tests/
│       ├── step-one.sh
│       └── step-two.sh
└── <lang>/                              ← starter solution files (optional)
    └── solution.<ext>
```

### `opencrafters.yml` — full schema

```yaml
name: "Human-readable challenge title"
description: "One-sentence summary shown in the TUI overview."   # optional
author: "your-username"                                           # optional
progression: ".opencrafters/progression.yml"                     # optional, this is the default

languages:
  python:
    executable: python/solution.py          # path relative to opencrafters.yml
  javascript:
    executable: javascript/solution.js
  rust:
    build: "cd rust && cargo build --release"   # optional shell command run before tests
    executable: rust/target/release/solution
  go:
    build: "cd go && go build -o solution ."
    executable: go/solution

steps:
  - id: step-slug           # lowercase-kebab-case, unique within the challenge
    name: "Step display name"
    description: |
      Multi-line description shown to the player. Be specific about:
      - What the program must read from stdin
      - What it must write to stdout
      - When it must exit with a non-zero code
    difficulty: 2           # integer 1 (very easy) to 5 (very hard)
    hints:
      - First hint (should nudge without spoiling).
      - Second hint (may be more direct).
    test: ".opencrafters/tests/step-slug.sh"
```

### `progression.yml` — default starter file

```yaml
preferredLanguage: python
currentStep: <first-step-id>
progress:
  <step-id>: 0    # 0 = not completed, 1 = completed
  # one entry per step
```

---

## Test script conventions

Every test script follows this exact template. **Do not deviate from this structure.**

```bash
#!/bin/bash

GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m'

passed=0
failed=0

test_case() {
  local description="$1"
  local input="$2"
  local expected_exit="$3"
  local expected_contains="$4"   # leave empty "" to skip output check

  output=$(printf '%s\n' "$input" | $PROGRAM 2>&1)
  got_exit=$?

  if [ $got_exit -ne $expected_exit ]; then
    echo -e "  ${RED}FAILED${NC} $description"
    echo "    expected exit $expected_exit, got $got_exit"
    ((failed++)); return
  fi

  if [ -n "$expected_contains" ] && [[ "$output" != *"$expected_contains"* ]]; then
    echo -e "  ${RED}FAILED${NC} $description"
    echo "    expected output to contain '$expected_contains', got '$output'"
    ((failed++)); return
  fi

  echo -e "  ${GREEN}PASSED${NC} $description"
  ((passed++))
}

echo "========================================="
echo " <Step name>"
echo "========================================="

# --- test cases grouped by sub-category ---

echo "========================================="
echo -e " Results: ${GREEN}$passed passed${NC}, ${RED}$failed failed${NC}"
echo "========================================="

[ $failed -eq 0 ]
```

Key rules:
- The player's program is always invoked via the `$PROGRAM` environment variable.
- Use `printf '%s\n'` to feed input, **not** `echo -e`.
- `expected_contains` is a substring match — use the minimal string that uniquely
  identifies the expected value (e.g. `"7"` not `"result: 7"`).
- Pass `""` as `expected_contains` when you only care about the exit code (error cases).
- **Each test script must include regression cases** that re-run the core scenarios from
  every earlier step — this is what makes `opencrafters test` catch regressions.

---

## Step design principles

### Progression
- Steps must build on each other. A player's solution that passes step N must be
  **extended** (not rewritten) to pass step N+1.
- Difficulty should ramp smoothly. Avoid jumping more than 1 difficulty level at a time.
- Aim for 4–8 steps per challenge. Fewer than 4 feels thin; more than 8 becomes a slog.

### Descriptions
- State precisely what the program reads from stdin and writes to stdout.
- Mention any error conditions that must cause a non-zero exit.
- Keep it under ~8 lines. Refer the player to hints for implementation guidance.
- Use concrete examples inline: `e.g. "3 + 4" → prints "7"`.

### Hints
- First hint: conceptual nudge (data structure, approach name).
- Second hint: more concrete (algorithm step, edge case to watch for).
- Never give away the full solution. Two to three hints per step is the sweet spot.

### Test cases — coverage checklist
For every step, the test script must include:
- [ ] Golden path: a representative happy-path case
- [ ] Boundary values: zero, negative numbers, empty collections, single elements
- [ ] Varying sizes: small input, medium input, large/long input
- [ ] Error cases: malformed input, out-of-range values, missing fields — each must exit non-zero
- [ ] Regression: one case from each prior step (verifies earlier behaviour wasn't broken)

---

## What to produce

### Create mode
1. Write `opencrafters.yml` in the current directory with at least 4 steps.
2. Create `.opencrafters/tests/<step-id>.sh` for every step.
3. Create `.opencrafters/progression.yml` with all steps at 0 and `currentStep` pointing
   to the first step.
4. Optionally create a minimal starter file for a sensible default language so the player
   has something to run immediately (even if it fails every test).

### Edit mode
1. Read the existing `opencrafters.yml` and `progression.yml` carefully.
2. Apply the user's request precisely — do not touch steps or files that were not mentioned.
3. If adding steps, append them to the `steps` list and add corresponding entries in
   `progression.yml` at `0`.
4. If adding steps, also update already-existing test scripts that should include
   regression coverage for the new content (usually none — regression flows forward,
   not backward).

---

## Quality bar

Before finishing, mentally run through each test script and ask:
- Is every `expected_contains` value actually present in the correct program's output?
- Are all error cases testing a genuinely distinct failure mode (not duplicates)?
- Does the difficulty curve feel right for someone new to the topic?
- Would a well-written solution in Python/JS/Rust pass all tests without modification?

If any answer is "no", fix it before writing the files.
