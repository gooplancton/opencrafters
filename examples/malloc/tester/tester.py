#!/usr/bin/env python3
"""Tester for "Build your own memory allocator".

Implements the CodeCrafters tester protocol: reads CODECRAFTERS_REPOSITORY_DIR
and CODECRAFTERS_TEST_CASES_JSON, runs the listed stages in order, stops at
the first failure and exits non-zero if any stage failed.

Most tests are scenarios in driver.c, a program that this tester runs with
`your_program.sh`, so with the player's library loaded. The driver simulates
a cache and a TLB and counts instructions, so results don't depend on how fast
the machine is. Times are shown, but never checked.
"""

import base64
import json
import os
import random
import re
import signal
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
DRIVER = os.path.join(HERE, "target", "driver")

YELLOW, BLUE, GREEN, RED, RESET = "\033[33m", "\033[94m", "\033[92m", "\033[91m", "\033[0m"


class TestFailed(Exception):
    def __init__(self, message, details="", pictures=()):
        super().__init__(message)
        self.details, self.pictures = details, pictures


class Logger:
    def __init__(self, prefix):
        self.prefix = prefix

    def _log(self, color, msg, prefix=None):
        for line in str(msg).split("\n"):
            print(f"{YELLOW}[{prefix or self.prefix}]{RESET} {color}{line}{RESET if color else ''}", flush=True)

    def info(self, msg):
        self._log(BLUE, msg)

    def success(self, msg):
        self._log(GREEN, msg)

    def error(self, msg):
        self._log(RED, msg)

    def plain(self, msg):
        self._log("", msg)

    def pictures(self, pictures):
        """Only the web app can draw these. Terminals get a hint, which the web app hides (OSC 7778)."""
        if pictures:
            print("\x1b]7778;hide\x07", end="")
            self._log("", "The web app shows how your allocator uses memory here.")
            print("\x1b]7778;show\x07" + "\n".join(pictures), flush=True)

    def program(self, msg):
        self._log("", msg, prefix="your_program")


def signal_name(code):
    """The signal behind an exit status, also if a shell passed it on."""
    number = -code if code < 0 else code - 128 if code > 128 else 0
    try:
        return signal.Signals(number).name
    except ValueError:
        return None


PICTURES = {"M": 7780, "C": 7781}  # memory maps and cache replays


def osc_picture(line):
    """A memory map or cache replay for the web app, as an escape sequence."""
    data = json.dumps(json.loads(line[2:]), separators=(",", ":")).encode()
    return f"\x1b]{PICTURES[line[0]]};{base64.b64encode(zlib.compress(data, 9)).decode()}\x07"


class Ctx:
    def __init__(self, log, repo, rng, tmp):
        self.log, self.repo, self.rng, self.tmp = log, repo, rng, tmp
        self.program = os.path.join(repo, "your_program.sh")
        self.logged = 0  # lines of the player's debug output shown so far

    def run(self, cmd, timeout, stdin=None, env=None):
        """Returns (exit code or None, stdout, stderr). Kills the whole process group on a timeout."""
        with tempfile.TemporaryFile(dir=self.tmp) as out, tempfile.TemporaryFile(dir=self.tmp) as err:
            p = subprocess.Popen(cmd, cwd=self.repo, stdin=subprocess.PIPE if stdin else subprocess.DEVNULL, stdout=out, stderr=err,
                                 start_new_session=True, env={**os.environ, **(env or {})})
            try:
                p.communicate(stdin, timeout=timeout)
                code = p.returncode
            except subprocess.TimeoutExpired:
                code = None
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
            out.seek(0), err.seek(0)
            return code, out.read(64 << 20).decode(errors="replace"), err.read(1 << 20).decode(errors="replace")

    def show_debug_output(self, stderr, limit=20):
        lines = stderr.splitlines()
        room = max(0, limit - self.logged)
        for line in lines[:room]:
            self.log.program(line[:300])
        if len(lines) > room > 0:
            self.log.program(f"... and {len(lines) - room} more lines")
        self.logged += min(len(lines), room)

    def scenario(self, name, timeout=20):
        """Runs a scenario of driver.c, which reports its own results."""
        cmd = [self.program, DRIVER, name, str(self.rng.randrange(1 << 31))]
        code, stdout, stderr = self.run(cmd, timeout)
        self.show_debug_output(stderr)
        details, pictures, failure = [], [], None
        for line in stdout.splitlines():
            kind, text = line[:1], line[2:]
            if kind == "I":
                self.log.info(text)
            elif kind == "S":
                self.log.success(text)
            elif kind == "D":
                details.append(text)
            elif kind == "F":
                failure = failure or text
            elif kind in PICTURES:
                pictures.append(osc_picture(line))
        if failure is None and code is None:
            hint = " Debug output slows it down a lot." if len(stderr) > 100_000 else ""
            failure = f"This didn't finish within {timeout} seconds. Is there an endless loop, a deadlock, or a long search in malloc or free?{hint}"
        elif failure is None and code != 0:
            sig = signal_name(code)
            failure = f"The program crashed with {sig}" if sig else f"The program stopped with exit code {code}"
            if stderr.strip():
                failure += f". Its last line on stderr: {stderr.strip().splitlines()[-1][:300]}"
        if failure:
            raise TestFailed(failure, "\n".join(details), pictures)

    def show_pictures(self, slug):
        """Shows what the player's allocator does, with small programs of their own. Never fails."""
        pictures = []
        for name in PICTURE_PROGRAMS.get(slug, []):
            code, stdout, _ = self.run([self.program, DRIVER, name, str(self.rng.randrange(1 << 31))], 10)
            if code == 0:
                pictures += [osc_picture(line) for line in stdout.splitlines() if line[:2] in ("M ", "C ")]
        self.log.pictures(pictures)

    def timing(self, name, text):
        """Compares the time a scenario takes with yours and with libc's allocator. Never fails."""
        seed = str(self.rng.randrange(1 << 31))
        values = []
        for cmd in ([self.program, DRIVER, name, seed], [DRIVER, name, seed]):
            code, stdout, _ = self.run(cmd, 20)
            found = re.search(r"^[\d.]+$", stdout, re.M)
            if code != 0 or not found:
                return
            values.append(found.group())
        self.log.info(text.format(*values) + " (for your information, not tested)")

    def compare(self, title, args, stdin=None, env=None, timeout=40):
        """A real program must print the same with and without the player's library."""
        self.log.info(f"$ ./your_program.sh {title}")
        want_code, want, want_err = self.run(args, timeout, stdin, env)
        if want_code != 0:
            raise TestFailed(f"The tester couldn't run `{title}`: {want_err.strip()[-300:]}")
        code, got, stderr = self.run([self.program, *args], timeout, stdin, env)
        self.show_debug_output(stderr)
        if code is None:
            raise TestFailed(f"The program didn't finish within {timeout} seconds. Without your allocator it does")
        if code != 0:
            sig = signal_name(code)
            last = stderr.strip().splitlines()[-1][:300] if stderr.strip() else ""
            raise TestFailed((f"The program crashed with {sig}" if sig else f"The program stopped with exit code {code}")
                             + ", but it works without your allocator" + (f". Its last line on stderr: {last}" if last else ""))
        if got != want:
            for i, (a, b) in enumerate(zip(want.splitlines() + [""], got.splitlines() + [""])):
                if a != b:
                    raise TestFailed(f"The program's output is different with your allocator. Line {i + 1} is {b[:100]!r}, expected {a[:100]!r}")
        self.log.success("✓ Works like without your allocator")


# --- Real programs

PY_WORK = """
import collections, hashlib, json, re, threading
def work(seed, out):
    words = [hashlib.md5(f"{seed}-{i}".encode()).hexdigest() for i in range(20000)]
    tree = {w[:3]: {w[3:6]: [w, i, None, 1.5]} for i, w in enumerate(words)}
    text = json.dumps(tree)
    again = json.loads(text)
    counts = collections.Counter(re.findall("[0-9]+", text))
    out[seed] = (again == tree, len(text), counts.most_common(3))
out = {}
threads = [threading.Thread(target=work, args=(s, out)) for s in range(4)]
[t.start() for t in threads]
[t.join() for t in threads]
print(sorted(out.items()))
"""

C_WORK = """
#include <stdio.h>
#include <string.h>
#include <math.h>
#include <pthread.h>
struct point { double x, y; char name[20]; };
static int compare(const struct point *a, const struct point *b) { return strcmp(a->name, b->name); }
%s
int main(void) { printf("%%d\\n", f0(1)); return 0; }
"""


def real_programs(cx):
    cx.compare("ls -l /usr/bin", ["ls", "-l", "/usr/bin"], env={"LC_ALL": "C"})
    lines = "".join(f"{cx.rng.randrange(10**9):x} {cx.rng.randrange(1000)}\n" for _ in range(200_000)).encode()
    cx.compare("sort --parallel=4  (200,000 lines)", ["sort", "--parallel=4", "-S", "20M"], stdin=lines, env={"LC_ALL": "C"})
    cx.compare("python3 work.py  (JSON, regular expressions and threads)", ["python3", "-c", PY_WORK], env={"PYTHONMALLOC": "malloc", "PYTHONHASHSEED": "0"})
    path = os.path.join(cx.tmp, "work.c")
    with open(path, "w") as f:
        f.write(C_WORK % "\n".join(f"static int f{i}(int x) {{ int s = {i}; for (int k = 0; k < x; k++) s += k * {i + 3} ^ s >> 2; return s; }}" for i in range(400)))
    cx.compare("gcc -O2 -S -o - work.c", ["gcc", "-O2", "-S", "-o", "-", path])


STAGES = {
    "mm1": ["fresh_blocks"],
    "bp2": ["bump"],
    "fr3": ["reuse"],
    "sp4": ["split", "split_small"],
    "co5": ["merge_forward", "merge_backward", "merge_random"],
    "ca6": ["zeroed", "zeroed_untouched"],
    "re7": ["resize"],
    "al8": ["alignment"],
    "sc9": ["search"],
    "lg1": ["large"],
    "th2": ["threads"],
    "rp3": [real_programs, "forks"],
    "sl4": ["hot_and_cold"],
    "hl5": ["dense"],
    "ao6": ["scramble_all", "scramble_half"],
    "cc7": ["coloring"],
    "hp8": ["huge_pages", lambda cx: cx.timing("chase", "Walking through 500,000 blocks in random order: {} ns per step, {} ns with libc's allocator")],
    "ff9": ["pack", "drain"],
    "rm1": ["trim", "waves"],
    "tc2": ["fast_path", lambda cx: cx.timing("bench", "4 threads, 1,000,000 times free and malloc each: {} ms, {} ms with libc's allocator")],
    "pc3": ["producer_consumer"],
    "te4": ["short_lived"],
    "fs5": ["false_sharing", "passive_sharing"],
    "ar6": ["arenas"],
    "ar7": ["arena_resets"],
}


# Pictures for some stages, from maps.h and replay.h.
PICTURE_PROGRAMS = {
    "sp4": ["map_split"],
    "co5": ["map_merge"],
    "sl4": ["map_kinds", "replay_list"],
    "hl5": ["map_dense", "replay_dense"],
    "ao6": ["map_order", "replay_order"],
    "cc7": ["replay_colors"],
    "hp8": ["replay_huge"],
    "ff9": ["map_fullest"],
    "fs5": ["map_owners"],
    "ar7": ["replay_reset"],
}


def run_stage(case, repo, rng, tmp, current):
    log = Logger(case["tester_log_prefix"])
    log.info(f"Running tests for {case['title']}")
    tests = STAGES.get(case["slug"])
    if tests is None:
        log.error(f'This tester doesn\'t know about stage "{case["slug"]}"')
        log.error("Test failed")
        return False
    cx = Ctx(log, repo, rng, tmp)
    try:
        for test in tests:
            if callable(test):
                test(cx)
            else:
                cx.scenario(test)
    except TestFailed as e:
        log.error(str(e))
        if e.details:
            log.plain(e.details)
        if e.pictures:
            log.pictures(e.pictures)
        else:
            cx.show_pictures(case["slug"])
        log.error("Test failed")
        return False
    if current:  # not for all the earlier stages that run again
        cx.show_pictures(case["slug"])
    log.success("Test passed.")
    return True


def main():
    repo = os.environ.get("CODECRAFTERS_REPOSITORY_DIR")
    cases = json.loads(os.environ.get("CODECRAFTERS_TEST_CASES_JSON", "[]"))
    if not repo or not cases:
        print("CODECRAFTERS_REPOSITORY_DIR and CODECRAFTERS_TEST_CASES_JSON must be set", file=sys.stderr)
        return 1
    seed = os.environ.get("OPENCRAFTERS_SEED")
    rng = random.Random(int(seed) if seed else None)
    with tempfile.TemporaryDirectory(prefix="opencrafters-malloc-") as tmp:
        for i, case in enumerate(cases):
            if i:
                print(flush=True)
            if not run_stage(case, os.path.abspath(repo), rng, tmp, i == 0):
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
