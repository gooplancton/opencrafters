# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Build and run

```bash
go build -o opencrafters ./cmd/   # build the CLI binary
make                               # same as above
make clean                         # remove the binary
```

Run the CLI from inside a challenge directory (or any subdirectory — it walks up to find `opencrafters.yml`):

```bash
./opencrafters                         # launch interactive TUI
./opencrafters test [--step id] [--language lang] [--only]
./opencrafters info [--step id]
./opencrafters set-language <lang>
```

There are no Go unit tests in this repo. Challenge correctness is verified by running the bash test scripts against an actual solution binary.

## Architecture

The codebase has three layers:

**`internal/state`** — Data types and loading. `Load()` walks up the filesystem from cwd to find `opencrafters.yml`, parses it along with the progression file, and returns `*AppState`. `AppState` holds `*ChallengeConfig` and `*Progression` plus path context. Key methods on `*AppState`: `StepByID`, `StepsUpTo`, `EffectiveLanguage`, `CompleteStep`, `SaveProgression`.

**`internal/actions`** — Stateless business logic, depends only on `*state.AppState` and `io.Writer`. `RunTest` runs test scripts sequentially (with regression checks via `StepsUpTo`) and advances progression on success. `BuildTestCmd` builds a chained `bash -c "... && ..."` command designed for `tea.ExecProcess` — it inherits the terminal so output flows naturally. `SetLanguage` updates and saves progression.

**`cmd/`** — Thin cobra wrappers. Each command calls `state.Load()` then delegates to `actions`. The root command (`RunE`) launches `tui.Start()` when invoked with no subcommand.

**`internal/tui`** — Bubbletea TUI. Three files: `tui.go` (root model, message types, page routing), `overview.go` (challenge info + step list), `step.go` (step detail + hint toggle + test runner). The TUI uses `tea.ExecProcess(BuildTestCmd(...), callback)` to suspend the TUI, run tests with full terminal I/O, then resume and deliver a `testFinishedMsg`. Styling lives in `styles.go` (lipgloss adaptive colors).

## Challenge format

Challenges live in any directory containing `opencrafters.yml`. The `.opencrafters/` subdirectory holds `progression.yml` and the `tests/` bash scripts. The `PROGRAM` env var is set to the absolute path of the player's executable before each test script runs.

Test scripts must use `printf '%s\n' "$input" | $PROGRAM 2>&1` (not `echo -e`) and exit non-zero when any case fails. Each script should include regression cases from all prior steps. See `.claude/commands/challenge.md` for the full schema reference and test script template — use `/challenge` to generate or extend a challenge.

## Key design decisions

- `io.Writer` abstraction in `RunTest` lets the same logic work in CLI (writes to `os.Stdout`) and was considered for TUI (ultimately `BuildTestCmd` + `tea.ExecProcess` is used instead, for natural terminal I/O).
- `BuildTestCmd` chains scripts with `&&` so the overall exit code reflects the full suite; `tea.ExecProcess` delivers the exit code back as `testFinishedMsg.processErr`.
- Progression is always saved to disk immediately after a step completes (`SaveProgression`), whether from the CLI or TUI.
- The TUI uses `tea.WithAltScreen()` and suspends (not embeds) the test runner, keeping the test output in the normal terminal scroll buffer.
