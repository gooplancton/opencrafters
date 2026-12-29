# OpenCrafters

An open source, self-hosted take on [CodeCrafters](https://codecrafters.io): build your own `<X>` from scratch, one stage at a time, with tests that run on every `git push`.

- **Web app**: browse courses, pick a language, read stage instructions and watch test logs stream in live.
- **Git workflow**: each attempt is a git repository served by OpenCrafters. `git push origin master` runs the tests and streams the results back to your terminal.
- **CodeCrafters course format**: courses use the [course-sdk](https://github.com/codecrafters-io/course-sdk) layout, and testers speak the CodeCrafters tester protocol, so existing courses and testers work as-is.

```
$ git push origin master
remote: Running tests on your code. Logs should appear shortly...
remote: [tester::#BA7] Running tests for Stage #2 (ba7): Basic arithmetic
remote: [tester::#BA7] $ printf '%s\n' '3 + 4' | ./your_program.sh
remote: [your_program] 7
remote: [tester::#BA7] ✓ Received 7
remote: ...
remote: [tester::#BA7] Test passed.
remote:
remote: Test passed. Congrats!
remote:
remote: Next up: Stage #3: Operator precedence
```

## Install

Download the archive for your platform from the [latest release](https://github.com/gooplancton/opencrafters/releases/latest) (macOS and Linux, Intel and ARM) and put `opencrafters` on your `PATH`:

```bash
# pick one of: darwin_arm64, darwin_amd64, linux_amd64, linux_arm64
platform=darwin_arm64
version=$(curl -fsSL https://api.github.com/repos/gooplancton/opencrafters/releases/latest | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p')
curl -fsSL "https://github.com/gooplancton/opencrafters/releases/download/${version}/opencrafters_${version}_${platform}.tar.gz" | tar -xz
sudo mv "opencrafters_${version}_${platform}/opencrafters" /usr/local/bin/
opencrafters --version
```

On macOS, if Gatekeeper blocks the binary, run `xattr -d com.apple.quarantine /usr/local/bin/opencrafters`.

You also need git, and the toolchain for whichever language you play in.

To build from source instead (Go 1.24+):

```bash
git clone https://github.com/gooplancton/opencrafters
cd opencrafters
make                                    # builds ./opencrafters
```

### Releasing

[`.github/workflows/release.yml`](.github/workflows/release.yml) builds the four binaries, runs the example course's tests, and attaches the archives and a `checksums.txt` to the tag's GitHub release. Start it either way:

- push a tag: `git tag v0.2.0 && git push origin v0.2.0` (the release is created with generated notes)
- or create a release on GitHub with a new tag (your release notes are kept; the archives are added to it)

To rebuild the archives for an existing tag, open **Actions → Release → Run workflow** and enter the tag.

## Quick start

```bash
git clone https://github.com/gooplancton/opencrafters   # for the example courses
cd opencrafters
make install-examples   # installs every course in examples/ (as links, so edits show up live)
opencrafters serve      # from any directory
```

`make install-examples` runs `opencrafters course add` for each example course. You can also serve a course directly: `opencrafters serve examples/calculator`.

Open http://localhost:4000, pick **Build your own calculator** and a language, then follow the setup page:

```bash
git clone http://localhost:4000/git/calculator-python-1a2b3c.git opencrafters-calculator-python
cd opencrafters-calculator-python
git commit --allow-empty -m 'test'
git push origin master                  # runs the tests for stage 1
```

From then on, the loop is the same as on CodeCrafters: read the instructions in the browser, write code, push. When a stage passes, you move on to the next one, and every later push also re-runs earlier stages to catch regressions.

Put the `opencrafters` binary on your `PATH` to use the helper commands from inside your repository:

| Command | What it does |
|---|---|
| `opencrafters test` | Tests your working tree, uncommitted changes included, against the current stage. Nothing is recorded. Add `--previous` to also run earlier stages. |
| `opencrafters submit` | Commits all changes and pushes them, which runs the tests and advances your progress. |

### AI feedback

Once a stage passes, you can have your solution reviewed like a pull request. Open [Claude Code](https://claude.com/claude-code) inside your repository and type:

```
/opencrafters-review      # the last stage you completed
/opencrafters-review 3    # or a particular one
```

It reads the code you wrote for that stage and posts its comments to the stage's **AI feedback** tab, next to the lines they are about. If you later change those lines, the comment is marked as changed. The review never edits your code or affects your progress.

The review runs in your own Claude Code, so OpenCrafters needs no API key, and your code goes only where your AI tool sends it. To use a different tool, ask it to run `opencrafters review context` and follow the instructions it prints. The `opencrafters` binary must be on your `PATH`.

New repositories come with the command. To add it to one created before this feature, run `opencrafters review install` inside it, or `opencrafters review install --global` to have it in every repository.

## Commands

```
opencrafters serve [course-dir|git-url...]
                                        start the web app and git server (default port 4000);
                                        git URLs and owner/repo are installed or updated first
opencrafters test [--previous]          test your working tree without submitting
opencrafters submit                     commit and push

opencrafters review install [--global]  add the /opencrafters-review command
opencrafters review context [stage]     print what an AI needs to review a stage
opencrafters review code <stage> <path> print a file as it was when you solved the stage
opencrafters review submit <stage> <file>
                                        post a review written as JSON

opencrafters course check               check a course for missing pieces
opencrafters course compile [lang]      compile starter_templates/ into compiled_starters/
                                        and generate first-stage solutions
opencrafters course test <lang|all> [stage,...]
                                        run the tester against solutions/<lang>/*
opencrafters course add <git-url|owner/repo|path>
                                        install (or update) a course in ~/.opencrafters/courses
opencrafters course fetch-tester [dir]  download (or build) codecrafters-io/<slug>-tester
```

`serve` loads courses from its arguments (directories, or git repositories to install), from `~/.opencrafters/courses`, and from the current directory if it is inside a course. Course files are re-read on every request, so edits to instructions show up on reload.

## Playing CodeCrafters courses

CodeCrafters publishes its courses and testers as open source, and you can play any of them by passing its GitHub URL:

```bash
opencrafters serve https://github.com/codecrafters-io/build-your-own-redis
```

The first time, this clones the course into `~/.opencrafters/courses` and fetches its tester from `codecrafters-io/<slug>-tester`: it downloads the latest release binary, or builds the tester from source with Go if there is no release for your platform. Later runs with the same URL update the course with `git pull --ff-only` instead of cloning it again. `owner/repo` shorthand works too (`opencrafters serve codecrafters-io/build-your-own-grep`).

You can also install courses without starting the server (`opencrafters course add <url>`), or from the browser: the catalog page has an **Add a challenge** box that takes a git URL or `owner/repo`. Installed courses are loaded by every later `opencrafters serve`.

Tests run natively on your machine (unless the course needs Docker, see below), so you need the toolchain for the language you pick (the starter's `README.md` and `codecrafters.yml` say which).

## How it works

```
 browser ──HTTP/SSE──┐
                     ▼
             opencrafters serve ──── ~/.opencrafters/
              │      ▲                ├── state.json      repos, progress, submissions, reviews
  git push ──▶│      │                ├── repos/<id>.git  bare repositories
  (smart HTTP)│      │ POST commit    ├── logs/<id>.log   test logs
              ▼      │                ├── cache/<id>      build output
                     │                ├── testers/<slug>  fetched testers
     post-receive hook                └── courses/<slug>  installed courses
```

1. Starting a course creates a bare repository from `compiled_starters/<lang>` (compiling `starter_templates/` on the fly if needed) and installs a `post-receive` hook.
2. The server hosts the repositories over git's smart HTTP protocol (`git http-backend`).
3. On a push to `master`, the hook sends the commit to the server, which exports it to a scratch directory and runs the tester. The output streams to the hook, which git relays to you as `remote:` lines, and to the browser over server-sent events.
4. When the tests pass, the stage is marked complete and the next stage becomes current.

Set `OPENCRAFTERS_HOME` to keep data somewhere other than `~/.opencrafters`.

## Writing a course

A course is a directory in the [course-sdk](https://github.com/codecrafters-io/course-sdk) format. These complete examples ship with this repository:

- [`examples/calculator`](examples/calculator): a small course (5 stages; Go, JavaScript and Python) with a bash tester.
- [`examples/uart`](examples/uart): **Build your own UART**, a 10-stage beginner hardware course in **SystemVerilog** or **[Spade](https://spade-lang.org)**: combinational logic, registers, clock dividers, shift registers, state machines, a UART transmitter and receiver, and a FIFO. Designs are simulated cycle by cycle with Icarus Verilog (and linted with Verilator) and failures come with a waveform, drawn as text in your terminal and as a timing diagram in the web app.
- [`examples/fpga-feed-handler`](examples/fpga-feed-handler): **Build your own FPGA feed handler**, the hardware follow-up to the UART course (11 stages, SystemVerilog or Spade): parse raw Ethernet/IPv4/UDP byte streams, decode little-endian market data as it streams in, keep reference prices in block RAM, trade in a pipeline, and send order messages, with wire-to-wire latency budgets counted in clock cycles. It uses the same feed format and strategy as the tick-to-trade course.
- [`examples/riscv-cpu`](examples/riscv-cpu): **Build your own RISC-V CPU**, a 16-stage hardware course (SystemVerilog or Spade) that goes from an ALU to a single-cycle RV32I core that runs compiled C and prints through a memory-mapped UART, then to a five-stage pipeline with forwarding, stalls, flushes, branch prediction and a cycles-per-instruction budget. Its tester compares every retired instruction with a reference model and names the first one that differs.
- [`examples/graphics-card`](examples/graphics-card): **Build your own graphics card**, a 15-stage hardware course in SystemVerilog and Spade that sends its picture over HDMI: video timing and a test pattern, then the TMDS encoding, serializers and the complete link, and finally text, scrolling tiles, sprites and Pong. The tester simulates the design at full resolution, plays the monitor on the other end of the cable, and shows the expected picture next to yours in the browser.
- [`examples/tick-to-trade`](examples/tick-to-trade): **Build your own tick-to-trade engine**, a 13-stage Rust course: a trading engine that reacts to UDP market data with binary orders over TCP, then gets fast (latency percentiles, busy polling, kernel timestamps) and tunes Linux (CPU pinning, `SCHED_FIFO`, `mlockall`, no page faults, huge pages). Its tests run directly on Linux, and in Docker on macOS. Its tester is Rust and checks the OS stages through `/proc`.
- [`examples/fast-decoder`](examples/fast-decoder): **Build your own FAST decoder**, a 21-stage Rust course that goes from reading pcap files through Ethernet, IPv4 and UDP headers to decoding FIX/FAST market data (presence maps, templates, field operators and repeating groups). Its tester is Python 3 (standard library only) and generates new random captures on every run.
- [`examples/jit-compiler`](examples/jit-compiler): **Build your own JIT compiler**, an 18-stage Rust course: an interpreter for a small bytecode, then a compiler that writes x86-64 or arm64 machine code into memory and runs it, a register allocator and optimizer, and tiering with on-stack replacement. Its tester uses `ptrace` to check that the generated code really runs and to count its instructions.
- [`examples/qr-reader`](examples/qr-reader): **Build your own QR code reader**, a 20-stage Rust and TypeScript (Bun) course that goes from raw pixels to text: thresholding, format information, masks, codewords, data modes and interleaved blocks, then Reed-Solomon error correction for damaged symbols, and photos with rotation, perspective, uneven light and noise. Its tester is Python 3 (standard library only) and draws new random images on every run.
- [`examples/https-server`](examples/https-server): **Build your own HTTPS server**, a 15-stage Rust and TypeScript (Node.js) course that puts TLS 1.3 under a plain HTTP server: records, the handshake, the key schedule, certificates, and finally real clients like curl. Players write the protocol and take the cryptography from a library, and each stage explains the primitives it uses. Its tester is Python 3 (standard library only) with its own TLS client, which names the mistake behind a wrong key or an undecryptable record.
- [`examples/malloc`](examples/malloc): **Build your own memory allocator**, a 25-stage C and Rust course: a `malloc` that runs real programs like Python and GCC, then extensions that make programs faster by placing blocks well (slabs, cache lines, address order, cache coloring), using huge pages, scaling to many threads without false sharing, and arenas. Its tester simulates a cache and a TLB and counts instructions, so results are the same on every machine.
- [`examples/profiler`](examples/profiler): **Build your own profiler**, a 19-stage C and Rust course: a sampling profiler for any Linux program, with `ptrace`, ELF symbols, threads, call stacks and flame graphs. Extensions unwind optimized code with DWARF tables, find hot source lines, and look for causes: waiting time, comparing profiles, and top-down analysis. Its tester profiles new programs on every run, which measure where their own time goes.
- [`examples/market-maker`](examples/market-maker): **Build your own market maker**, an 18-stage Python course that needs no knowledge of finance: order books, quotes and profit attribution, then inventory risk (Avellaneda-Stoikov), informed traders (markouts, Glosten-Milgrom, the microprice), fees, queues, news, hedging, and a competition against other market makers. Its tester runs the strategy in simulated markets, new ones every time, and shows where the profit came from.
- [`examples/llm`](examples/llm): **Build your own LLM**, a 38-stage Python and Rust course based on Andrej Karpathy's [nanochat](https://github.com/karpathy/nanochat): the tokenizer, attention, sampling, a KV cache, chat and a calculator the model can use, up to a conversation with a real model with 561 million weights (a 1.1 GB download). Extensions add watermarks that prove a text came from your model, speculative decoding, 8-bit quantization, and GPU kernels in CUDA C++, which run on the CPU if you don't have an NVIDIA GPU. The tester makes new random models on every run and compares every number with a NumPy reference.

Run `/challenge` in Claude Code to generate or extend a course.

```
my-course/
├── course-definition.yml          metadata, languages, extensions and stages
├── stage_descriptions/            <ext>-<NN>-<slug>.md instructions (markdown + mustache)
├── starter_templates/
│   ├── all/code/                  files shared by every language
│   └── <lang>/{config.yml,code/}  per-language starter code
├── compiled_starters/<lang>/      generated by `opencrafters course compile`
├── solutions/<lang>/NN-<slug>/code/
├── dockerfiles/                   <buildpack>-<version>.Dockerfile per language (needed by the Docker runner)
├── opencrafters.yml               optional OpenCrafters settings, e.g. `runner: docker`
└── tester/test.sh                 the course's tester (or fetch one with `course fetch-tester`)
                                   (+ optional tester/build.sh for testers that need compiling)
```

The authoring loop is the same as with course-sdk:

```bash
cd my-course
opencrafters course check
opencrafters course compile
opencrafters course test all
opencrafters serve                 # play it in the browser
```

### Program interface

Each starter has `.codecrafters/compile.sh` and `.codecrafters/run.sh`. Build output should go to `${OPENCRAFTERS_CACHE_DIR:-/tmp}/...`: each repository has its own cache folder, so two of them can be tested at the same time. Before running the tester, OpenCrafters runs `compile.sh` from the repository root (its output is shown with a `[compile]` prefix) and copies `run.sh` to `your_program.sh`, which is what the tester executes. Players run `./your_program.sh` locally; it is generated from both scripts by `course compile`.

### Tester protocol

A tester is a directory with an executable `test.sh`. OpenCrafters runs it from the player's code directory with:

| Variable | Value |
|---|---|
| `CODECRAFTERS_REPOSITORY_DIR` | the code under test |
| `CODECRAFTERS_TEST_CASES_JSON` | `[{"slug": "ba7", "tester_log_prefix": "tester::#BA7", "title": "Stage #2 (ba7): Basic arithmetic"}, ...]`: the current stage, then earlier stages |
| `TESTER_DIR` | the tester directory |

Testers can also embed waveforms for the web app in their output: an `ESC ] 7777 ; <base64 JSON> BEL` escape sequence (invisible in terminals) is drawn as a timing diagram, and text between `ESC ] 7778 ; hide BEL` and `ESC ] 7778 ; show BEL` is only shown in terminals. See `examples/uart/tester/sim.py` for the JSON format.

**Memory maps** show which parts of memory a program uses, in several steps with a slider. The sequence is `ESC ] 7780 ; <data> BEL`, where the data is JSON, compressed with zlib and encoded as base64:

```json
{
  "title": "Where are the nodes of the list?",
  "cell": 64, "tile": 4096, "columns": 64, "complete": true,
  "layers": [
    {"name": "Kind of block", "type": "kinds", "labels": ["node", "buffer"], "several": "both"},
    {"name": "In use", "type": "scale", "top": 100, "unit": "% in use"}
  ],
  "frames": [
    {"label": "100 nodes", "note": "100 blocks on 2 pages", "tiles": {"0x7f15a7010000": ["001z...", "zzzk..."]}}
  ]
}
```

- A tile (such as a page) has `tile / cell` cells, drawn in rows of `columns`. `complete` is false if you left out some tiles.
- Each layer is a way to color the cells. A tile has a string for each layer, with one character per cell: `.` if it's empty, else a digit from `0` to `z` (0 to 35).
- In a `scale` layer, `z` stands for the value `top`. Optional `low` and `high` replace the numbers in the legend. In a `kinds` layer, the digit is an index into up to 3 `labels`, and `z` means `several` of them.

`examples/malloc/tester/maps.h` creates such maps.

**Cache replays** play the addresses that a program reads through simulated caches, step by step. The sequence is `ESC ] 7781 ; <data> BEL`, with data in the same encoding:

```json
{
  "title": "Reading the first bytes of each buffer, 4 times",
  "caches": [
    {"name": "L1 cache", "unit": "cache line", "line": 64, "sets": 64, "places": 8},
    {"name": "TLB, 4 KiB pages", "unit": "page", "line": 4096, "sets": 1, "places": 64, "pages": "small"},
    {"name": "TLB, 2 MiB pages", "unit": "huge page", "line": 2097152, "sets": 1, "places": 32, "pages": "large"}
  ],
  "cases": [
    {"label": "64 x 1 MiB", "start": 139629056, "steps": [1048576, 1048576, -2097152], "large": "0000"}
  ]
}
```

- `start` is the first address, and each step leads to the next one. Up to about 2,000 reads work well.
- The browser simulates the caches. In each set, a new line replaces the one that wasn't used for the longest time.
- A cache with `pages` only gets the reads whose digit in `large` is `0` (`small`) or `1` (`large`). A cache that no case uses isn't shown.

`examples/malloc/tester/replay.h` creates such replays.

`opencrafters test` and the output of a push leave these sequences out, so they only reach the web app.

The tester exits 0 when every test case passed. This is the protocol CodeCrafters testers (built with [tester-utils](https://github.com/codecrafters-io/tester-utils)) already implement. The calculator's tester is plain bash (`tester/lib.sh`) and is a good starting point for new courses.

### Running tests in Docker

By default, tests run natively. A course that needs a particular OS (like the tick-to-trade course's Linux tuning stages) can ask for Docker in `opencrafters.yml`:

```yaml
runner: docker
docker:
  capabilities: [SYS_NICE, IPC_LOCK]   # optional, from an allow-list
native:                                # optional: what it takes to run without Docker on Linux
  requires: [python3, gcc]
  languages:
    rust: [cargo >= 1.84]
```

With a `native` section, tests run directly on Linux machines that have all of these commands. If one is missing, they run in Docker, and the course page says what to install. On other systems they always run in Docker. All example courses have this section.

The Docker runner works like CodeCrafters' remote runner:

1. It builds an image from the course's newest `dockerfiles/<buildpack>-<version>.Dockerfile` for the player's language, with the player's code as the build context. The Dockerfile can prefetch dependencies.
2. It adds a layer containing the tester, and runs `tester/build.sh` if there is one. Docker's layer cache makes both steps nearly free after the first run.
3. It runs the container with the player's code streamed in on stdin, not bind-mounted. This works with any Docker host, including the VMs behind Docker Desktop and Colima, which can't see macOS temporary folders. A named volume mounted at `$OPENCRAFTERS_CACHE_DIR` keeps build caches between runs, in a separate folder for each repository.

Courses can only request the capabilities `SYS_NICE`, `IPC_LOCK`, `SYS_RESOURCE` and `NET_ADMIN`: no privileged mode, no host mounts.

On macOS, use [Colima](https://github.com/abiosoft/colima) (`brew install colima docker && colima start --cpu 4`) or Docker Desktop.

| Variable | Effect |
|---|---|
| `OPENCRAFTERS_RUNNER=native\|docker` | Overrides the choice of runner, e.g. to use Docker on Linux too |
| `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` | Passed to image builds |
| `OPENCRAFTERS_DOCKER_BUILD_NETWORK=host` | Builds images on the host network, for proxies that only listen on the host |

## Differences from CodeCrafters

- Everything runs locally: there are no accounts, and tests run natively unless a course needs Docker.
- All stages are enabled, extensions included; there is no extension picker.
- There are no code examples, leaderboards or community solutions.
