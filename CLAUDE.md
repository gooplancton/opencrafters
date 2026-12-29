# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Build and run

```bash
go build -o opencrafters ./cmd/   # build the CLI binary
make                               # same as above
make install-examples               # `course add` every course in examples/ (symlinks into $OPENCRAFTERS_HOME/courses)
make clean                         # remove the binary
```

```bash
./opencrafters serve examples/calculator     # web app + git server on :4000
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

Courses can opt into Docker with `opencrafters.yml` (`runner: docker`, plus allow-listed capabilities), loaded into `course.Course.Config`. `tester.Execute` dispatches on `Course.Runner(lang)` (overridable with `OPENCRAFTERS_RUNNER`): on Linux, a course with a `native` section runs without Docker if the commands it lists are installed (`requirements.go`). `docker.go` builds `opencrafters/<course>-<lang>` from the course Dockerfile plus a tester layer (running `tester/build.sh`), then runs `init.sh` in the container with the code streamed as a tarball on stdin. Nothing is bind-mounted, so it works with Colima and Docker Desktop. Code is always extracted with fresh mtimes (`tar -m`) so incremental builds never keep a stale binary.

**`internal/install`**: installs courses from a git URL, GitHub `owner/repo` or local path into `$OPENCRAFTERS_HOME/courses` (clone, or `git pull --ff-only` if already installed from the same URL; local paths are symlinked) and fetches a missing tester. Used by `serve`, `course add` and `POST /api/courses` (the catalog's "Add a challenge" form).

**`internal/store`**: JSON persistence in `$OPENCRAFTERS_HOME/state.json` (repos, progress, submissions, AI reviews) plus `logs/<submission>.log`.

**`internal/gitrepo`**: creates bare repos from starter code, installs the `post-receive` hook (which calls `opencrafters hook post-receive`), exports commits, and serves repos through `git http-backend` (CGI) with per-write flushing so hook output streams to the pusher.

**`internal/server`**: HTTP server. `api.go` has the JSON API, `runner.go` runs submissions (per-repo lock, log fan-out to file + HTTP stream + SSE, progression), `events.go` is the SSE hub. The web UI is a no-build vanilla JS SPA in `web/` embedded with `go:embed`; `app.js` handles routing, live logs (byte offsets keep SSE chunks and fetched logs in sync) and ANSI rendering, including five private OSC sequences testers can emit: 7777 (base64 JSON waveform, drawn as SVG by `renderWaveform`), 7779 (base64 JSON with PNG pictures, shown side by side by `renderImages`), 7780 (base64 of zlib-compressed JSON with a memory map, drawn by the `<memory-map>` element), 7781 (same encoding, addresses that the `<cache-replay>` element plays through a simulated cache and TLB; both formats are in the README) and 7778 hide/show (terminal-only text).

**AI feedback** (`internal/server/review.go`, `internal/gitrepo/diff.go`, `cmd/review.go`): the player's own AI tool reviews a completed stage. New repos contain `.claude/commands/opencrafters-review.md` (from `review_command.md`), which only tells Claude Code to run `opencrafters review context`; that prints `review_guide.md` filled in by the server, so guidance changes reach existing clones. The reviewed code is the latest passing push for the stage, compared with the last passing push of an earlier stage. `review submit` posts a JSON file (a file because Claude Code won't pre-approve JSON inside a shell command). Comments are validated against the reviewed commit and stored with their code snippet. Render them with `course.UntrustedMarkdownToHTML`, never `MarkdownToHTML`.

**`cmd/`**: cobra commands. `serve` writes `$OPENCRAFTERS_HOME/server.json` so the git hook and `opencrafters test` can find the server. `test` derives the server and repo id from the `origin` remote URL (`http://host/git/<id>.git`) and uploads a tarball of the working tree.

## Key design decisions

- Pushes are always accepted (post-receive, not pre-receive), like CodeCrafters; the hook only reports test results.
- The server owns all state and runs all tests: the hook and `opencrafters test` are thin HTTP clients that stream the response body, with the outcome in the `X-Opencrafters-Status` HTTP trailer.
- A push runs the current stage first, then all earlier stages as regression tests. Passing marks every tested stage complete and advances to the next stage. `opencrafters test` never changes progress.
- Tests run natively unless the course's `opencrafters.yml` says `runner: docker`. On Linux, those run natively too if what their `native` section lists is installed. Courses are re-read from disk on every request.

## Courses

See `.claude/commands/challenge.md` for the full course format and authoring guide (use `/challenge` to generate or extend a course), and `examples/calculator` for the reference course. Its tester is bash (`tester/lib.sh` + `tester/stages/<slug>.sh`) and mimics tester-utils log output.
