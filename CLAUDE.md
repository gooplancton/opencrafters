# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Build and run

```bash
go build -o opencrafters ./cmd/   # build the CLI binary
make                               # same as above
make clean                         # remove the binary
```

```bash
./opencrafters serve                         # web app + git server on :4000, with every course in examples/
./opencrafters serve https://github.com/codecrafters-io/build-your-own-redis   # install + serve
./opencrafters test [--previous]             # from inside a player's repo clone
./opencrafters submit
./opencrafters course check|compile|test     # from inside a course directory
./opencrafters course add <url|path>
./opencrafters course fetch-tester [dir]
```

Set `OPENCRAFTERS_HOME` to a scratch directory when experimenting so you don't touch `~/.opencrafters`.

There are no Go unit tests. Verify changes by running `opencrafters course test all` in `examples/calculator` and by playing a course end to end: `serve`, create a repo in the browser (or `POST /api/repos`), clone it, push.

## Architecture

**`internal/course`**: loads courses in the CodeCrafters course-sdk format (`course-definition.yml`, `stage_descriptions/`, `starter_templates/`, `compiled_starters/`, `solutions/`). Renders stage descriptions (mustache via `cbroglie/mustache`, then goldmark). `CompileStarter` and `CompileFirstStageSolution` port course-sdk's compilers (template rendering, `.gitignore` merging, `your_program.sh` generation, the "Uncomment the" uncommenter).

**`internal/tester`**: `Run` executes a tester using the CodeCrafters tester protocol (`test.sh` with `CODECRAFTERS_REPOSITORY_DIR`, `CODECRAFTERS_TEST_CASES_JSON`, `TESTER_DIR`), after running `.codecrafters/compile.sh` and copying `.codecrafters/run.sh` to `your_program.sh`. `Resolve` finds a course's tester (`<course>/tester/` or `$OPENCRAFTERS_HOME/testers/<slug>`); `Fetch` downloads/builds `codecrafters-io/<slug>-tester`.

Courses can opt into Docker with `opencrafters.yml` (`runner: docker`, plus allow-listed capabilities), loaded into `course.Course.Config`. `tester.Execute` dispatches on `Course.Runner()` (overridable with `OPENCRAFTERS_RUNNER`). `docker.go` builds `opencrafters/<course>-<lang>` from the course Dockerfile plus a tester layer (running `tester/build.sh`), then runs `init.sh` in the container with the code streamed as a tarball on stdin. Nothing is bind-mounted, so it works with Colima and Docker Desktop. Code is always extracted with fresh mtimes (`tar -m`) so incremental builds never keep a stale binary.

**`internal/install`**: installs courses from a git URL, GitHub `owner/repo` or local path into `$OPENCRAFTERS_HOME/courses` (clone, or `git pull --ff-only` if already installed from the same URL; local paths are symlinked) and fetches a missing tester. Used by `serve`, `course add` and `POST /api/courses` (the catalog's "Add a challenge" form).

**`examples/`**: the example courses, embedded in the binary by `examples/examples.go` (a new example course must be added to its `//go:embed` list). `install.ExampleDirs` serves the checkout's `examples/` when `serve` runs inside the repository (live edits), and otherwise unpacks the embedded copies to `$OPENCRAFTERS_HOME/examples` (re-unpacked when their content hash changes; executable bits are restored for `*.sh` and shebang files). Keep build output out of course directories (the tick-to-trade tester builds into `~/.cache/opencrafters-testers/`), or it gets embedded.

**`internal/store`**: JSON persistence in `$OPENCRAFTERS_HOME/state.json` (repos, progress, submissions) plus `logs/<submission>.log`.

**`internal/gitrepo`**: creates bare repos from starter code, installs the `post-receive` hook (which calls `opencrafters hook post-receive`), exports commits, and serves repos through `git http-backend` (CGI) with per-write flushing so hook output streams to the pusher.

**`internal/server`**: HTTP server. `api.go` has the JSON API, `runner.go` runs submissions (per-repo lock, log fan-out to file + HTTP stream + SSE, progression), `events.go` is the SSE hub. The web UI is a no-build vanilla JS SPA in `web/` embedded with `go:embed`; `app.js` handles routing, live logs (byte offsets keep SSE chunks and fetched logs in sync) and ANSI rendering, including two private OSC sequences testers can emit: 7777 (base64 JSON waveform, drawn as SVG by `renderWaveform`) and 7778 hide/show (terminal-only text).

**`cmd/`**: cobra commands. `serve` writes `$OPENCRAFTERS_HOME/server.json` so the git hook and `opencrafters test` can find the server. `test` derives the server and repo id from the `origin` remote URL (`http://host/git/<id>.git`) and uploads a tarball of the working tree.

## Key design decisions

- Pushes are always accepted (post-receive, not pre-receive), like CodeCrafters; the hook only reports test results.
- The server owns all state and runs all tests: the hook and `opencrafters test` are thin HTTP clients that stream the response body, with the outcome in the `X-Opencrafters-Status` HTTP trailer.
- A push runs the current stage first, then all earlier stages as regression tests. Passing marks every tested stage complete and advances to the next stage. `opencrafters test` never changes progress.
- Tests run natively unless the course's `opencrafters.yml` says `runner: docker`. Courses are re-read from disk on every request.

## Courses

See `.claude/commands/challenge.md` for the full course format and authoring guide (use `/challenge` to generate or extend a course), and `examples/calculator` for the reference course. Its tester is bash (`tester/lib.sh` + `tester/stages/<slug>.sh`) and mimics tester-utils log output.
