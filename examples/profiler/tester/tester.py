#!/usr/bin/env python3
"""Tester for "Build your own profiler".

Implements the CodeCrafters tester protocol: reads CODECRAFTERS_REPOSITORY_DIR
and CODECRAFTERS_TEST_CASES_JSON, runs the listed stages in order, stops at
the first failure and exits non-zero if any stage failed.

The profiled programs (targets.py) measure the time of their own functions, so
profiles are compared with what really happened, on any machine. What the
player reads from files is compared with a reference (elf.py).
"""

import bisect
import collections
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import elf  # noqa: E402
import targets  # noqa: E402

YELLOW, BLUE, GREEN, RED, RESET = "\033[33m", "\033[94m", "\033[92m", "\033[91m", "\033[0m"
TOLERANCE = 10  # percentage points between a profile and the truth
MIN_RATE = 100  # samples per second


class TestFailed(Exception):
    def __init__(self, message, details=""):
        super().__init__(message)
        self.details = details


class WrongShares(TestFailed):
    pass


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

    def program(self, msg):
        self._log("", msg, prefix="your_program")


class Truth(dict):
    """The CPU time of each function, and in `wall` the time from start to end. On a busy
    machine a thread also waits for a CPU, and Linux calls that "running" too."""
    wall = None


Result = collections.namedtuple("Result", "code stdout stderr wall")


class Ctx:
    def __init__(self, log, repo, rng, tmp):
        self.log, self.repo, self.rng, self.tmp = log, repo, rng, tmp
        self.program = os.path.join(repo, "your_program.sh")
        self.builder = targets.Builder(tmp)
        self.truth_file, self.out = os.path.join(tmp, "truth"), os.path.join(tmp, "out")

    def run(self, args, shown=None, stdin=b"", timeout=20):
        """Runs the player's program. `shown` is the command in the log."""
        if shown:
            self.log.info(f"$ ./your_program.sh {shown}")
        for f in (self.truth_file, self.out):
            if os.path.exists(f):
                os.remove(f)
        with tempfile.TemporaryFile(dir=self.tmp) as out, tempfile.TemporaryFile(dir=self.tmp) as err, tempfile.TemporaryFile(dir=self.tmp) as inp:
            inp.write(stdin)
            inp.seek(0)
            start = time.monotonic()
            p = subprocess.Popen([self.program, *args], cwd=self.repo, stdin=inp, stdout=out, stderr=err,
                                 start_new_session=True, env={**os.environ, "TRUTH": self.truth_file})
            try:
                code = p.wait(timeout)
            except subprocess.TimeoutExpired:
                code = None
            wall = time.monotonic() - start
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
            out.seek(0), err.seek(0)
            result = Result(code, out.read().decode(errors="replace"), err.read(1 << 20).decode(errors="replace"), wall)
        lines = result.stderr.splitlines()
        for line in lines[:15]:
            self.log.program(line[:300])
        if len(lines) > 15:
            self.log.program(f"... and {len(lines) - 15} more lines")
        if code is None:
            raise TestFailed(f"Your program didn't finish within {timeout} seconds. Is a process or a thread still stopped?")
        return result

    def expect_ok(self, result):
        if result.code:
            raise TestFailed(f"Expected exit code 0, got {describe_code(result.code)}")

    def profile(self, command, target, extra=(), stdout="finished\n", code=0, shown=None):
        """Profiles a program. Returns (lines of the profile, truth). The program must work as usual."""
        shown = shown or f"{command} -o profile.txt -- ./program"
        result = self.run([*command.split(), "-o", self.out, *extra, "--", target], shown)
        if result.stdout != stdout:
            raise TestFailed(f"The program's output is different under your profiler: expected {stdout!r}, got {result.stdout[:200]!r}")
        if result.code != code:
            raise TestFailed(f"The program should end with exit code {code}, and so should yours. Got {describe_code(result.code)}")
        return self.output_file(), self.truth()

    def output_file(self):
        if not os.path.exists(self.out):
            raise TestFailed("Your program didn't create the file given with -o")
        with open(self.out, errors="replace") as f:
            return f.read().splitlines()

    def truth(self):
        if not os.path.exists(self.truth_file):
            return {}
        with open(self.truth_file) as f:
            rows = [line.rsplit(" ", 2) for line in f]
        truth = Truth({key: float(time) for key, time, _ in rows})
        truth.wall = {key: float(wall) for key, _, wall in rows}
        return truth

    def compare_lines(self, got, want, what="stdout", context=lambda i: ""):
        got = got.splitlines() if isinstance(got, str) else got
        for i, line in enumerate(want):
            if i >= len(got):
                raise TestFailed(f"Expected {len(want)} lines on {what}, got {len(got)}. Line {i + 1} should be:\n    {line}{context(i)}")
            if got[i].rstrip() != line:
                raise TestFailed(f"Line {i + 1} of {what} is wrong{context(i)}\nexpected: {line}\ngot:      {got[i][:300]}")
        if len(got) > len(want):
            raise TestFailed(f"Expected {len(want)} lines on {what}, got {len(got)}. The first extra line is:\n    {got[len(want)][:300]}")


def describe_code(code):
    number = -code if code < 0 else code - 128 if code > 128 else 0
    try:
        return f"{code} ({signal.Signals(number).name})"
    except ValueError:
        return str(code)


def signal_exit(sig):
    return 128 + sig


# --- Comparing profiles with the truth

def shares_match(counts, truth):
    total, true_total = max(1, sum(counts.values())), sum(truth.values())
    return (all(abs(100 * v / true_total - 100 * counts.get(k, 0) / total) <= TOLERANCE for k, v in truth.items())
            and sum(v for k, v in counts.items() if k not in truth) <= total * TOLERANCE / 100)


def check_shares(cx, counts, truth, what="CPU time"):
    """Both are dicts. Other entries in `counts` must be small."""
    if getattr(truth, "wall", None) and not shares_match(counts, truth) and shares_match(counts, truth.wall):
        cx.log.info("This machine is busy: comparing with the time that functions took, including the wait for a CPU")
        truth = truth.wall
    total, true_total = sum(counts.values()), sum(truth.values())
    if not total:
        raise TestFailed("The profile has no samples")
    rows, wrong = [], None
    for key, value in sorted(truth.items(), key=lambda kv: -kv[1]):
        want, got = 100 * value / true_total, 100 * counts.get(key, 0) / total
        mark = "✓" if abs(want - got) <= TOLERANCE else "✗"
        rows.append(f"  {mark} {want:5.1f}% of its {what}, {got:5.1f}% in your profile: {shorten(key)}")
        if mark == "✗" and wrong is None:
            wrong = f"{shorten(key)} used {want:.1f}% of the {what}, but has {got:.1f}% of your samples"
    others = {k: v for k, v in counts.items() if k not in truth}
    if wrong is None and 100 * sum(others.values()) / total > TOLERANCE:
        wrong = f"{100 * sum(others.values()) / total:.1f}% of your samples are in places where the program spent almost no {what}"
    if wrong:
        rows += [f"  ? {100 * v / total:5.1f}% in your profile only: {shorten(k)}" for k, v in sorted(others.items(), key=lambda kv: -kv[1])[:6]]
        raise WrongShares(wrong, "\n".join(rows))
    cx.log.success("\n".join(rows))


def shorten(key):
    return key if len(key) < 150 else key[:70] + " ... " + key[-70:]


def check_rate(cx, samples, duration, what="of CPU time"):
    rate = samples / duration
    if rate < MIN_RATE:
        raise WrongShares(f"{samples} samples for {duration:.2f} seconds {what} are {rate:.0f} per second, expected at least {MIN_RATE}")
    cx.log.success(f"✓ {samples} samples for {duration:.2f} seconds {what}")


def parse_top(lines, kind="function"):
    """The output of `top` and `hot`: returns {name: count}."""
    if not lines or not re.fullmatch(r"samples: \d+", lines[0]):
        raise TestFailed(f"The first line of the profile should look like `samples: 512`, got {lines[0][:100]!r}" if lines else "The profile is empty")
    total, counts, before = int(lines[0].split()[1]), {}, None
    for i, line in enumerate(lines[1:], 2):
        m = re.fullmatch(r"\s*(\d+\.\d)%\s+(\d+)\s+(\S.*)", line)
        if not m:
            raise TestFailed(f"Line {i} of the profile should look like `61.3% 314 {'parse_header' if kind == 'function' else 'program.c:17'}`, got {line[:100]!r}")
        percent, count, name = float(m[1]), int(m[2]), m[3]
        if name in counts:
            raise TestFailed(f"{name} appears twice in the profile")
        if abs(percent - 100 * count / total) > 0.11:
            raise TestFailed(f"Line {i}: {count} of {total} samples are {100 * count / total:.1f}%, not {percent}%")
        if before and count > before:
            raise TestFailed(f"Line {i} has more samples than the line before. Sort by the number of samples, largest first")
        counts[name], before = count, count
    if sum(counts.values()) != total:
        raise TestFailed(f"The counts of all lines add up to {sum(counts.values())}, but the first line says {total}")
    return counts


def parse_folded(lines):
    counts = {}
    for i, line in enumerate(lines, 1):
        m = re.fullmatch(r"(\S.*) (\d+)", line)
        if not m:
            raise TestFailed(f"Line {i} of the profile should look like `main;parse;read_token 42`, got {line[:200]!r}")
        if m[1] in counts:
            raise TestFailed(f"This stack appears twice in the profile: {shorten(m[1])}")
        counts[m[1]] = int(m[2])
    if not counts:
        raise TestFailed("The profile is empty")
    return counts


def from_root(counts, roots):
    """Cuts off what's above main or a thread's function."""
    found = collections.Counter()
    for stack, count in counts.items():
        frames = stack.split(";")
        at = next((i for i, f in enumerate(frames) if f in roots), None)
        found[";".join(frames[at:]) if at is not None else stack] += count
    return found


# --- Stages

def test_tm1(cx):
    target = cx.builder.compile("""
int main(void) {
    double wall = WALL;
    WORK(1500)
    struct timespec t = {0, 250000000};
    nanosleep(&t, NULL);
    note("cpu", seconds(CLOCK_PROCESS_CPUTIME_ID)), note("wall", WALL - wall);
    write_truth();
    puts("finished");
}""", targets.FRAMES)
    lines, truth = cx.profile("stat", target, shown="stat -o stat.txt -- ./program")
    values = {}
    for key, pattern in (("wall", r"\d+\.\d{3}"), ("user", r"\d+\.\d{3}"), ("sys", r"\d+\.\d{3}"), ("exit", r"\d+")):
        i = len(values)
        if i >= len(lines) or not re.fullmatch(f"{key}: {pattern}", lines[i]):
            raise TestFailed(f"Line {i + 1} should look like `{key}: {'0' if key == 'exit' else '0.512'}`, got {lines[i] if i < len(lines) else 'nothing'!r}")
        values[key] = float(lines[i].split()[1])
    if len(lines) != 4:
        raise TestFailed(f"Expected 4 lines, got {len(lines)}")
    cpu = values["user"] + values["sys"]
    if abs(values["wall"] - truth["wall"]) > 0.1:
        raise TestFailed(f"The program ran for {truth['wall']:.3f} seconds, but you measured {values['wall']}")
    if abs(cpu - truth["cpu"]) > 0.05:
        raise TestFailed(f"The program used {truth['cpu']:.3f} seconds of CPU time, but user and sys add up to {cpu:.3f}")
    cx.log.success(f"✓ wall: {values['wall']}, user: {values['user']}, sys: {values['sys']}")

    def simple(args, shown, last, code, stdout="", stdin=b""):
        r = cx.run(["stat", "-o", cx.out, "--", *args], f"stat -o stat.txt -- {shown}", stdin)
        if r.stdout != stdout:
            raise TestFailed(f"Expected {stdout!r} on stdout, got {r.stdout[:200]!r}")
        if r.code != code:
            raise TestFailed(f"Expected exit code {code}, got {describe_code(r.code)}")
        if last:
            got = cx.output_file()
            if len(got) != 4 or got[3] != last:
                raise TestFailed(f"Expected `{last}` on line 4 of the file, got {got[3] if len(got) > 3 else 'nothing'!r}")
            cx.log.success(f"✓ {last}")
        else:
            cx.log.success(f"✓ Exit code {code}")

    status = cx.rng.randrange(2, 100)
    simple(["sh", "-c", f"exit {status}"], f"sh -c 'exit {status}'", f"exit: {status}", status)
    simple(["printf", "[%s]", "two words", "", "-o"], "printf '[%s]' 'two words' '' -o", "exit: 0", 0, "[two words][][-o]")
    simple(["cat"], "cat", "exit: 0", 0, "hello\n", b"hello\n")
    simple(["sh", "-c", "kill -SEGV $$"], "sh -c 'kill -SEGV $$'", "signal: 11", signal_exit(11))
    simple(["./no-such-program"], "./no-such-program", None, 127)


def static_target(cx):
    return cx.builder.compile(targets.varied(cx.rng), ["-O1", "-no-pie"], prelude=False)


def library(cx, strip=True):
    path = cx.builder.compile(targets.varied(cx.rng, 30), ["-O2", "-shared", "-fPIC"], "libwork.so", prelude=False)
    if strip:
        subprocess.run(["strip", path], check=True)
    return path


def test_sy2(cx):
    program, stripped = static_target(cx), library(cx)
    for path, name in ((program, "program"), (stripped, "libwork.so  (stripped)"), (sys.executable, os.path.basename(sys.executable))):
        want = [f"{a:#x} {size} {n}" for a, size, n, _ in elf.Elf(path).functions()]
        result = cx.run(["symbols", path], f"symbols {name}")
        cx.expect_ok(result)
        cx.compare_lines(result.stdout, want)
        cx.log.success(f"✓ {len(want)} functions, the last one is: {want[-1]}" if want else "✓ No functions")
    result = cx.run(["symbols", os.path.join(cx.repo, "your_program.sh")], "symbols your_program.sh  (a text file)")
    if result.code != 1:
        raise TestFailed(f"This isn't an ELF file. Expected exit code 1, got {describe_code(result.code)}")
    cx.log.success("✓ Exit code 1")


def addresses_in(cx, e, count):
    """Addresses in code, some at the borders of functions, and some outside of all."""
    base, text = e.section(".text")
    functions = [f for f in e.functions() if f[1]]
    found = [base + cx.rng.randrange(len(text)) for _ in range(count // 2)]
    for _ in range(count // 2):
        a, size, _, _ = cx.rng.choice(functions)
        found.append(cx.rng.choice([a, a + size - 1, a + size, a + size // 2, a - 1]))
    return found + [0, base - 0x10000 if base > 0x10000 else 1, 2**63]


def ask(cx, command, path, name, addresses, want, timeout=20):
    stdin = "".join(f"{a:#x}\n" for a in addresses)
    result = cx.run([command, path], f"{command} {name} < addresses.txt  ({len(addresses):,} addresses)", stdin.encode(), timeout)
    cx.expect_ok(result)
    cx.compare_lines(result.stdout, want, context=lambda i: f" (address {addresses[i]:#x})" if i < len(addresses) else "")
    return result


def test_rs3(cx):
    for path, name, count in ((static_target(cx), "program", 300), (library(cx), "libwork.so", 300)):
        e = elf.Elf(path)
        addresses = addresses_in(cx, e, count)
        resolve = e.resolver()
        want = [resolve(a) for a in addresses]
        ask(cx, "resolve", path, name, addresses, want)
        cx.log.success(f"✓ {len(want)} correct, such as {addresses[0]:#x} → {want[0]}")
    many = "".join(f'asm(".globl f{i}\\n.type f{i},@function\\nf{i}: .skip 24, 0x90\\n.size f{i}, 20");\n' for i in range(50000))
    big = cx.builder.compile(many + "int main(void) { return 0; }", ["-O1", "-no-pie"], prelude=False)
    e = elf.Elf(big)
    resolve = e.resolver()
    addresses = addresses_in(cx, e, 400000)
    result = ask(cx, "resolve", big, "big_program", addresses, [resolve(a) for a in addresses], timeout=3)
    cx.log.success(f"✓ {len(addresses):,} addresses in a program with 50,000 functions took {result.wall:.2f} seconds (limit: 3)")


def snapshot(cx, target, after, stdout="finished\n", code=3, shown="./program"):
    lines, _ = cx.profile("snapshot", target, ["--after", str(after)], stdout, code, f"snapshot -o snapshot.txt --after {after} -- {shown}")
    return lines


def expect_field(lines, i, key, want):
    got = lines[i] if i < len(lines) else "nothing"
    if got != f"{key}: {want}":
        raise TestFailed(f"Expected line {i + 1} to be `{key}: {want}`, got {got!r}")


def test_pt4(cx):
    (a, b), source = targets.phases(cx.rng)
    target = cx.builder.compile(source, [*targets.FRAMES, "-no-pie"])
    for after, function in ((100, a), (350, b)):
        lines = snapshot(cx, target, after)
        expect_field(lines, 0, "function", function)
        cx.log.success(f"✓ After {after} ms, the program was in {function}")
    source = cx.builder.compile(targets.TIMERS, [*targets.FRAMES, "-no-pie"])
    snapshot(cx, source, 100, "enough signals\n", signal_exit(signal.SIGUSR1), "./uses_signals")
    cx.log.success("✓ A program that uses signals still gets them, and a signal can end it")
    lines, _ = cx.profile("snapshot", "true", ["--after", "300"], "", 0, "snapshot -o snapshot.txt --after 300 -- true")
    expect_field(lines, 0, "function", "none")
    cx.log.success("✓ function: none, because the program had already ended")


def test_pi5(cx):
    (a, b), source = targets.phases(cx.rng)
    target = cx.builder.compile(source, [*targets.FRAMES, "-pie", "-fPIE"])
    lines = snapshot(cx, target, 100)
    expect_field(lines, 0, "function", a)
    expect_field(lines, 1, "module", "program")
    cx.log.success(f"✓ function: {a}, module: program")
    work = targets.names(cx.rng, 1)[0]
    lib = cx.builder.compile((targets.PHASE % work).replace("static ", ""),
                             [*targets.FRAMES, "-shared", "-fPIC", "-Wl,-Ttext-segment=0x40000"], "libwork.so")
    subprocess.run(["strip", lib], check=True)
    folder = os.path.dirname(lib)
    user = cx.builder.compile(f'void {work}(double); int main(void) {{ {work}(WALL + 0.3); puts("finished"); return 3; }}',
                              [*targets.FRAMES, "-pie", "-fPIE", f"-L{folder}", f"-Wl,-rpath,{folder}"], libs=["-l:libwork.so"])
    lines = snapshot(cx, user, 150, shown="./program_with_library")
    expect_field(lines, 0, "function", work)
    expect_field(lines, 1, "module", "libwork.so")
    cx.log.success(f"✓ function: {work}, module: libwork.so")


def build_flat(cx):
    return cx.builder.compile(targets.flat(cx.rng), targets.FRAMES)


def test_sm6(cx):
    lines, truth = cx.profile("top", build_flat(cx), code=5)
    counts = parse_top(lines)
    check_shares(cx, counts, truth)
    check_rate(cx, sum(counts.values()), sum(truth.values()))
    target = cx.builder.compile(targets.TIMERS, targets.FRAMES)
    cx.profile("top", target, stdout="enough signals\n", code=signal_exit(signal.SIGUSR1), shown="top -o profile.txt -- ./uses_signals")
    cx.log.success("✓ A program that uses signals still gets all of them")


def test_cp7(cx):
    _, source = targets.sleepy(cx.rng)
    lines, truth = cx.profile("top", cx.builder.compile(source, targets.FRAMES), stdout="epoll_wait was interrupted at most 3 times\n")
    counts = parse_top(lines)
    check_shares(cx, counts, truth)
    check_rate(cx, sum(counts.values()), sum(truth.values()))
    cx.log.success("✓ The program's system calls weren't interrupted")


def test_th8(cx):
    lines, truth = cx.profile("top", cx.builder.compile(targets.threaded(cx.rng), targets.FRAMES), code=6)
    counts = parse_top(lines)
    check_shares(cx, counts, truth)
    check_rate(cx, sum(counts.values()), sum(truth.values()))


def test_fp9(cx):
    info, source = targets.nested(cx.rng)
    lines, truth = cx.profile("stacks", cx.builder.compile(source, targets.FRAMES))
    counts = parse_folded(lines)
    check_shares(cx, from_root(counts, info["roots"]), truth)
    check_rate(cx, sum(counts.values()), sum(truth.values()))
    if lines != sorted(lines, key=lambda line: line.rsplit(" ", 1)[0].encode()):
        raise TestFailed("The lines aren't sorted by stack")
    depth = cx.rng.randrange(250, 400)
    (down, leaf), source = targets.recursive(cx.rng, depth)
    lines, _ = cx.profile("stacks", cx.builder.compile(source, targets.FRAMES), shown="stacks -o profile.txt -- ./recursive_program")
    counts = from_root(parse_folded(lines), ["main"])
    best = max(counts, key=counts.get).split(";")
    if best != ["main"] + [down] * depth + [leaf]:
        raise TestFailed(f"Expected main, then {depth} times {down}, then {leaf}. Your most common stack has {len(best)} frames and {best.count(down)} times {down}: {shorten(';'.join(best))}")
    cx.log.success(f"✓ {depth} nested calls of {down}")


def random_folded(rng, functions=14, stacks=40):
    names = targets.names(rng, functions)
    counts = {}
    for _ in range(stacks):
        stack = ["main"]
        for _ in range(rng.randrange(0, 7)):
            stack.append(rng.choice(names))
        counts[";".join(stack)] = rng.randrange(1, 500)
    counts["main;std::vector<int>::push_back(int const&);operator new"] = rng.randrange(100, 300)
    lines = [f"{s} {c}" for s, c in counts.items()]
    rng.shuffle(lines)
    return counts, lines


def write(cx, name, lines):
    path = os.path.join(cx.tmp, name)
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    return path


def test_rp1(cx):
    example = {"main;parse;read": 30, "main;parse": 10, "main;parse;parse;read": 20, "main;draw": 40}
    for counts, lines, name in ((example, [f"{s} {c}" for s, c in example.items()], "small.txt"), (*random_folded(cx.rng), "large.txt")):
        self_, total = collections.Counter(), collections.Counter()
        for stack, count in counts.items():
            frames = stack.split(";")
            self_[frames[-1]] += count
            for f in set(frames):
                total[f] += count
        rows = sorted(total, key=lambda f: (-total[f], -self_[f], f.encode()))
        want = ["self total function"] + [f"{self_[f]} {total[f]} {f}" for f in rows]
        path = write(cx, name, lines)
        result = cx.run(["report", path], f"report {name}")
        cx.expect_ok(result)
        cx.compare_lines(result.stdout, want)
        cx.log.success(f"✓ {len(rows)} functions")


def test_fg2(cx):
    example = {"main;draw": 40, "main;parse": 10, "main;parse;read": 50}
    for counts, lines, name in ((example, [f"{s} {c}" for s, c in example.items()], "small.txt"), (*random_folded(cx.rng), "large.txt")):
        path = write(cx, name, lines)
        result = cx.run(["flamegraph", path], f"flamegraph {name} > flame.svg")
        cx.expect_ok(result)
        check_svg(cx, counts, result.stdout)


def check_svg(cx, counts, svg):
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as e:
        raise TestFailed(f"The output isn't well-formed XML: {e}. Do you escape < and & in names?")
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise TestFailed('The root element should be <svg xmlns="http://www.w3.org/2000/svg" ...>')
    total = sum(counts.values())
    tree = collections.Counter()
    for stack, count in counts.items():
        frames = tuple(stack.split(";"))
        for i in range(1, len(frames) + 1):
            tree[frames[:i]] += count
    boxes = []
    for g in root.iter("{http://www.w3.org/2000/svg}g"):
        title, rect = g.find("{*}title"), g.find("{*}rect")
        if title is not None and rect is not None:
            try:
                boxes.append((title.text, *(float(rect.get(k)) for k in ("x", "y", "width", "height"))))
            except TypeError:
                raise TestFailed(f"The <rect> of {title.text!r} needs x, y, width and height")
    if not boxes:
        raise TestFailed("There are no <g> elements with a <title> and a <rect>")
    used = set()

    def place(path, x0, parent_y):
        """Finds the box of a stack, and then those of its callees above it."""
        count = tree[path]
        width = 1200 * count / total
        title = f"{path[-1]} ({count} samples, {100 * count / total:.1f}%)"
        where = " → ".join(path)
        if width >= 0.5:
            found = [i for i, b in enumerate(boxes) if i not in used and b[0] == title and abs(b[1] - x0) < 0.6 and
                     (parent_y is None or abs(b[2] + b[4] - parent_y) < 1.1)]
            if not found:
                near = [b for b in boxes if b[0] == title]
                hint = f". A box with this title is at x={near[0][1]:g}, y={near[0][2]:g}, with height {near[0][4]:g}" if near else ". No box has this title"
                raise TestFailed(f"Expected a box for {where} with the title {title!r} at x={x0:.1f}" + (f", ending at y={parent_y:g}, where its caller's box starts" if parent_y is not None else "") + hint)
            box = boxes[found[0]]
            used.add(found[0])
            if abs(box[3] - width) > 0.6:
                raise TestFailed(f"The box for {where} is {box[3]:g} wide. {count} of {total} samples should be {width:.1f} wide")
            parent_y = box[2]
        x = x0
        for child in sorted((p for p in tree if p[:-1] == path), key=lambda p: p[-1].encode()):
            place(child, x, parent_y)
            x += 1200 * tree[child] / total

    place(("main",), 0, None)
    if len(used) != len(boxes) and len(boxes) - len(used) > sum(1200 * c / total < 0.5 for c in tree.values()):
        raise TestFailed(f"Expected {len(used)} boxes, got {len(boxes)}")
    cx.log.success(f"✓ {len(used)} boxes in the right places")


def unwind_targets(cx):
    yield cx.builder.compile(targets.varied(cx.rng), ["-O2", "-fomit-frame-pointer"], prelude=False), "program"
    yield cx.builder.compile(targets.varied(cx.rng), ["-O2", "-fno-omit-frame-pointer", "-shared", "-fPIC"], "libwork.so", prelude=False), "libwork.so"
    with open("/proc/self/maps") as f:
        yield next(line.split()[-1] for line in f if re.search(r"/libc[.-]", line)), "libc.so.6"


def code_addresses(cx, e, fdes, count):
    found = []
    for _ in range(count):
        start, end, _, _ = cx.rng.choice(fdes)
        found.append(cx.rng.choice([start, end - 1, end, cx.rng.randrange(start, end), cx.rng.randrange(start, end)]))
    return found + [0, 2**62]


def test_eh1(cx):
    for path, name in unwind_targets(cx):
        e = elf.Elf(path)
        fdes = elf.eh_frame(e)
        ordered = sorted(f[:2] for f in fdes)
        starts = [f[0] for f in ordered]
        addresses = code_addresses(cx, e, fdes, 2000)
        want = []
        for a in addresses:
            i = bisect.bisect_right(starts, a) - 1
            want.append(f"{ordered[i][0]:#x}-{ordered[i][1]:#x}" if i >= 0 and a < ordered[i][1] else "none")
        ask(cx, "fde", path, name, addresses, want)
        cx.log.success(f"✓ {len(want):,} correct, in a file with {len(fdes):,} FDEs")


def test_cf2(cx):
    for path, name in unwind_targets(cx):
        e = elf.Elf(path)
        fdes = elf.eh_frame(e)
        addresses = code_addresses(cx, e, fdes, 1000)
        want = [elf.unwind_row(e, fdes, a) or "none" for a in addresses]
        ask(cx, "cfi", path, name, addresses, want)
        cx.log.success(f"✓ {len(want):,} correct, with {len(set(want))} different answers, such as {want[3]}")


def test_uw3(cx):
    known, source = targets.frameless(cx.rng)
    target = cx.builder.compile(source, targets.NO_FRAMES)
    lines, truth = cx.profile("stacks", target)
    counts = collections.Counter()
    for stack, count in parse_folded(lines).items():
        counts[";".join(f for f in stack.split(";") if f in known) or stack] += count
    check_shares(cx, counts, truth)
    check_rate(cx, sum(counts.values()), sum(truth.values()))


def test_ln1(cx):
    folder = os.path.join(cx.tmp, "lines")
    os.makedirs(os.path.join(folder, "include"), exist_ok=True)
    f, g, h = (kind + name for kind, name in zip(("first_", "second_", "shared_"), targets.names(cx.rng, 3)))
    with open(os.path.join(folder, "include", "shared.h"), "w") as out:
        out.write("\n" * cx.rng.randrange(400) + f"static inline int {h}(int n) {{\n    for (int i = 0; i < n; i++)\n        n = n * 3 ^ i;\n    return n;\n}}\n")
    sources = []
    for name, function in (("first.c", f), ("second.c", g)):
        sources.append(os.path.join(folder, name))
        with open(sources[-1], "w") as out:
            out.write('#include "include/shared.h"\n' + "\n" * cx.rng.randrange(300) + targets.varied(cx.rng).replace("int main(void) { return 0; }", f"int {function}(int n) {{\n    return {h}(n) + 1;\n}}"))
    with open(sources[1], "a") as out:
        out.write("int main(void) {\n    return 0;\n}\n")
    # Both files may have functions with the same name.
    text = open(sources[1]).read()
    open(sources[1], "w").write(re.sub(r"\b(" + "|".join(targets.VERBS) + r")_(\w+)\b(?=\()", lambda m: m[0] + "_2", text))
    for flags, name in ((["-O2"], "program"), (["-O0"], "program_without_optimization")):
        path = os.path.join(folder, name)
        subprocess.run(["gcc", "-g", "-gdwarf-5", "-w", *flags, "-o", path, *sources], check=True, cwd=folder)
        e = elf.Elf(path)
        table = elf.line_table(e)
        base, text = e.section(".text")
        rows = [r[0] for s in table for r in s]
        addresses = [base + cx.rng.randrange(len(text)) for _ in range(500)] + [cx.rng.choice(rows) + cx.rng.choice([0, -1]) for _ in range(500)] + [0]
        want = [elf.line_of(table, a) for a in addresses]
        ask(cx, "lines", path, name, addresses, want)
        cx.log.success(f"✓ {len(want):,} correct, such as {addresses[0]:#x} → {want[0]}")


def test_an2(cx):
    source = targets.hot_lines(cx.rng)
    target = cx.builder.compile(source, targets.FRAMES)
    with open(target + ".c") as f:
        hot = [i for i, line in enumerate(f, 1) if "// hot" in line]
    lines, truth = cx.profile("hot", target)
    counts = parse_top(lines, "line")
    check_shares(cx, counts, {f"program.c:{hot[int(k[4:])]}": v for k, v in truth.items()})
    check_rate(cx, sum(counts.values()), sum(truth.values()))


def test_wl1(cx):
    info, source = targets.waiting(cx.rng)
    lines, truth = cx.profile("stacks --wall", cx.builder.compile(source, targets.FRAMES))
    known = set(info["names"]) | set(info["roots"])
    counts = collections.Counter()
    for stack, count in parse_folded(lines).items():
        frames = stack.split(";")
        kept = [f for f in frames[:-1] if f in known] + ([frames[-1]] if frames[-1] in known or frames[-1].startswith("[") else [])
        counts[re.sub(r"\[(clock_)?nanosleep\]", "[sleep]", ";".join(kept)) or stack] += count
    for root in info["roots"]:
        cx.log.info(f"The thread that starts in {root}:")
        mine = {k: v for k, v in counts.items() if k.split(";")[0] == root}
        wanted = {k: v for k, v in truth.items() if k.split(";")[0] == root}
        if root == "main":  # it also waits for the others at the end
            mine = {k: v for k, v in mine.items() if k != "main;[futex]"}
        check_shares(cx, mine, wanted, "time")
        check_rate(cx, sum(mine.values()), sum(wanted.values()), "of time")


def test_df2(cx):
    names = targets.names(cx.rng, 9)
    before = {f: cx.rng.randrange(20, 200) for f in names[:8]}
    after = {f: round(v * cx.rng.choice([1, 1, 0.3, 2.5])) for f, v in before.items() if f != names[0]}
    after[names[8]] = cx.rng.randrange(100, 400)

    def folded(counts, scale):
        lines = []
        for f, c in counts.items():
            part = cx.rng.randrange(1, c * scale)
            lines += [f"main;{f} {part}", f"main;{cx.rng.choice(names)}_caller;{f} {c * scale - part}"]
        cx.rng.shuffle(lines)
        return lines

    for scale in (1, cx.rng.randrange(3, 9)):
        a, b = write(cx, "before.txt", folded(before, 1)), write(cx, "after.txt", folded(after, scale))
        sums = sum(before.values()), sum(after.values())
        rows = []
        for f in names:
            x, y = 100 * before.get(f, 0) / sums[0], 100 * after.get(f, 0) / sums[1]
            rows.append((-abs(y - x), f, x, y))
        result = cx.run(["diff", a, b], "diff before.txt after.txt")
        cx.expect_ok(result)
        got = []
        for i, line in enumerate(result.stdout.splitlines(), 1):
            m = re.fullmatch(r"([+-]\d+\.\d) (\d+\.\d)% (\d+\.\d)% (\S+)", line)
            if not m:
                raise TestFailed(f"Line {i} should look like `+12.3 10.0% 22.3% parse_header`, got {line[:100]!r}")
            got.append((m[4], float(m[1]), float(m[2]), float(m[3])))
        want = [(f, y - x, x, y) for _, f, x, y in sorted(rows)]
        if sorted(g[0] for g in got) != sorted(names):
            missing = set(names) - {g[0] for g in got}
            raise TestFailed(f"{missing.pop()} is missing" if missing else "Only list functions that have samples of their own, each of them once")
        for g in got:
            w = next(w for w in want if w[0] == g[0])
            if any(abs(p - q) > 0.11 for p, q in zip(g[1:], w[1:])):
                raise TestFailed(f"Expected `{w[1]:+.1f} {w[2]:.1f}% {w[3]:.1f}% {w[0]}`, got `{g[1]:+.1f} {g[2]:.1f}% {g[3]:.1f}% {g[0]}`")
        for p, q in zip(got, got[1:]):
            if abs(q[1]) > abs(p[1]) + 0.05:
                raise TestFailed(f"{q[0]} changed more than {p[0]}, and should come first")
        cx.log.success(f"✓ {sums[0]} samples before, {sums[1] * scale} after. The largest change: {want[0][1]:+.1f} for {want[0][0]}")


def test_td3(cx):
    kinds = ["retiring", "bad speculation", "frontend bound", "backend bound"]
    for verdict in cx.rng.sample(range(4), 4):
        parts = [cx.rng.uniform(5, 15) for _ in range(4)]
        parts[verdict] += 45
        total = sum(parts)
        cycles = cx.rng.randrange(10**9, 10**10)
        slots = 4 * cycles
        retired, bad, front = (int(slots * p / total) for p in parts[:3])
        recovery = bad // 16
        events = {"cycles": cycles, "instructions": int(retired * cx.rng.uniform(0.7, 0.99)), "uops_issued.any": retired + bad - 4 * recovery,
                  "uops_retired.retire_slots": retired, "idq_uops_not_delivered.core": front, "int_misc.recovery_cycles": recovery,
                  "context-switches": cx.rng.randrange(1000)}
        order = list(events)
        cx.rng.shuffle(order)
        suffix = cx.rng.choice(["", ":u"])
        lines = ["# started on Mon Dec 28 10:00:00 2026", ""] + [f"{events[k]},,{k}{suffix},{cx.rng.randrange(10**9)},{cx.rng.choice(['100.00', '83.21'])},," for k in order]
        path = write(cx, "counters.csv", lines)
        result = cx.run(["topdown", path], "topdown counters.csv")
        cx.expect_ok(result)
        shares = [retired, retired and events["uops_issued.any"] - retired + 4 * recovery, front]
        shares = [100 * s / slots for s in shares]
        shares.append(100 - sum(shares))
        got = result.stdout.splitlines()
        want = [f"ipc: {events['instructions'] / cycles:.2f}"] + [f"{k}: {s:.1f}%" for k, s in zip(kinds, shares)] + [f"verdict: {kinds[verdict]}"]
        for i, w in enumerate(want):
            g = got[i] if i < len(got) else "nothing"
            numbers = [re.search(r"-?\d+\.\d+", t) for t in (g, w)]
            close = all(numbers) and abs(float(numbers[0][0]) - float(numbers[1][0])) < 0.11 and re.sub(r"-?\d+\.\d+", "", g) == re.sub(r"-?\d+\.\d+", "", w)
            if g != w and not (close and i > 0):
                raise TestFailed(f"Expected line {i + 1} to be `{w}`, got {g!r}", "The file:\n" + "\n".join(lines[2:]))
        if len(got) != len(want):
            raise TestFailed(f"Expected {len(want)} lines, got {len(got)}")
        cx.log.success(f"✓ {want[0]}, {want[-1]}")
    lines = [re.sub(r"^\d+", "<not counted>", line) if "idq" in line else line for line in lines]
    result = cx.run(["topdown", write(cx, "counters.csv", lines)], "topdown counters.csv  (with an event that wasn't counted)")
    if result.code != 1 or "idq_uops_not_delivered.core" not in result.stderr:
        raise TestFailed(f"Expected exit code 1, and the name of the missing event on stderr. Got exit code {describe_code(result.code)}")
    cx.log.success("✓ Exit code 1, and the event's name on stderr")


STAGES = {name[5:]: f for name, f in list(globals().items()) if name.startswith("test_")}


def run_stage(case, repo, rng, tmp):
    log = Logger(case["tester_log_prefix"])
    log.info(f"Running tests for {case['title']}")
    test = STAGES.get(case["slug"])
    if test is None:
        log.error(f'This tester doesn\'t know about stage "{case["slug"]}"')
        log.error("Test failed")
        return False
    stage_tmp = tempfile.mkdtemp(dir=tmp)
    try:
        try:
            test(Ctx(log, repo, rng, stage_tmp))
        except WrongShares as e:
            # Samples are random, and other programs on this machine compete for the CPU.
            log.info(f"{e}. This can be bad luck or a busy machine: trying once more")
            test(Ctx(log, repo, rng, tempfile.mkdtemp(dir=stage_tmp)))
    except TestFailed as e:
        log.error(str(e))
        if e.details:
            log.plain(e.details)
        log.error("Test failed")
        return False
    finally:
        shutil.rmtree(stage_tmp, ignore_errors=True)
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
    with tempfile.TemporaryDirectory(prefix="opencrafters-profiler-") as tmp:
        for i, case in enumerate(cases):
            if i:
                print(flush=True)
            if not run_stage(case, os.path.abspath(repo), rng, tmp):
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
