#!/usr/bin/env python3
"""Tester for "Build your own JIT compiler".

Implements the CodeCrafters tester protocol: reads CODECRAFTERS_REPOSITORY_DIR
and CODECRAFTERS_TEST_CASES_JSON, runs the listed stages in order, stops at
the first failure and exits non-zero if any stage failed.

Programs are checked against a reference model (refvm.py), and ptrace shows
whether generated machine code does the work (probe.py). Nothing here depends
on the architecture.
"""

import json
import os
import random
import re
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import probe  # noqa: E402
import refvm  # noqa: E402

YELLOW, BLUE, GREEN, RED, RESET = "\033[33m", "\033[94m", "\033[92m", "\033[91m", "\033[0m"

CRASHES = {
    signal.SIGSEGV: "a bad memory access: often a wrong jump or call offset, an unbalanced stack, a clobbered register or memory that isn't executable",
    signal.SIGILL: "the CPU ran bytes that aren't a valid instruction: check your encodings and jump offsets",
    signal.SIGBUS: "a misaligned or invalid memory access: is the stack pointer a multiple of 16?",
    signal.SIGFPE: "on x86-64, `idiv` faults if the divisor is zero or the quotient doesn't fit",
    signal.SIGTRAP: "the CPU ran a breakpoint instruction: did execution run past the end of your code?",
    signal.SIGABRT: "the program aborted",
}


class TestFailed(Exception):
    def __init__(self, message, details=""):
        super().__init__(message)
        self.details = details


class Logger:
    def __init__(self, prefix):
        self.prefix = prefix

    def _log(self, color, msg):
        for line in str(msg).split("\n"):
            print(f"{YELLOW}[{self.prefix}]{RESET} {color}{line}{RESET if color else ''}", flush=True)

    def info(self, msg):
        self._log(BLUE, msg)

    def success(self, msg):
        self._log(GREEN, msg)

    def error(self, msg):
        self._log(RED, msg)

    def plain(self, msg):
        self._log("", msg)


class Outcome:
    def __init__(self, code, stdout, stderr, timed_out=False):
        self.code, self.stdout, self.stderr, self.timed_out = code, stdout, stderr, timed_out


def dedent(source):
    """Programs in this file are indented to fit the code around them."""
    lines = source.strip("\n").splitlines()
    margin = min(len(line) - len(line.lstrip()) for line in lines if line.strip())
    return "\n".join(line[margin:] for line in lines).rstrip() + "\n"


class Ctx:
    def __init__(self, log, repo, rng, slug, tmp):
        self.log, self.repo, self.rng, self.slug, self.tmp = log, repo, rng, slug, tmp
        self.count = 0

    # ---- running programs

    def path(self, source, name="program"):
        path = os.path.join(self.tmp, f"{name}.jasm")
        with open(path, "w") as f:
            f.write(source)
        return path

    def command(self, mode, path, args):
        return [os.path.join(self.repo, "your_program.sh"), mode, path, *map(str, args)]

    def run(self, mode, source, args, timeout=10):
        cmd = self.command(mode, self.path(source), args)
        try:
            p = subprocess.run(cmd, cwd=self.repo, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return Outcome(None, "", "", timed_out=True)
        return Outcome(p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace"))

    # ---- checking results

    @staticmethod
    def last_error(outcome):
        """The last useful line of stderr."""
        lines = [line.strip() for line in outcome.stderr.splitlines()]
        lines = [line for line in lines if line and not line.startswith("note: ")]
        return lines[-1][:200] if lines else ""

    def problem(self, outcome, want):
        """Returns (kind, message) for the first difference, or None."""
        if outcome.timed_out:
            return "timeout", "The program didn't finish within 10 seconds. Is a jump going to the wrong place, or a register losing its value?"
        code = outcome.code
        sig = -code if code < 0 else code - 128 if code > 128 else 0
        if sig in CRASHES:
            return f"signal {sig}", f"Your program crashed with {signal.Signals(sig).name} ({CRASHES[sig]})"
        got = outcome.stdout.split("\n")
        if got and got[-1] == "":
            got.pop()
        for i, line in enumerate(want.lines):
            if i >= len(got):
                last = self.last_error(outcome)
                extra = f". The last line on stderr is: {last}" if last else ""
                has = f"it only has {len(got)} line{'s' * (len(got) != 1)}" if got else "it's empty"
                return "missing", f"Expected {line} on line {i + 1} of stdout, but {has}{extra}"
            if got[i].strip() != line:
                what = "main's result" if want.trap is None and i == len(want.lines) - 1 else f"line {i + 1} of stdout"
                return "value", f"Expected {what} to be {line}, got {got[i].strip()[:100]}"
        if len(got) > len(want.lines):
            why = f" (the program traps: {want.trap})" if want.trap else ""
            return "extra", f"Expected {len(want.lines)} line(s) on stdout{why}, got an extra line: {got[len(want.lines)][:100]}"
        if want.trap:
            message = f"trap: {want.trap}"
            if message not in [line.strip() for line in outcome.stderr.splitlines()]:
                return "trap", f"Expected `{message}` on stderr, got {self.last_error(outcome) or 'nothing'}"
            if code != 1:
                return "code", f"Expected exit code 1 after a trap, got {code}"
        elif code != 0:
            last = self.last_error(outcome)
            return "code", f"Expected exit code 0, got {code}{': ' + last if last else ''}"
        return None

    def listing(self, source, args, limit=60):
        lines = source.rstrip().split("\n")
        shown = lines if len(lines) <= limit else lines[:limit - 10] + [f"  ... {len(lines) - limit + 10} more lines"]
        args = " ".join(map(str, args)) or "none"
        return f"\nThe program (main's arguments: {args}):\n\n" + "\n".join("    " + line for line in shown)

    def fail_program(self, mode, source, args, want, problem, shrunk=False):
        details = self.listing(source, args)
        if want.lines and len(want.lines) <= 8:
            details += "\n\nExpected stdout:\n" + "\n".join("    " + line for line in want.lines)
        if want.trap:
            details += f"\n\nExpected on stderr: trap: {want.trap}"
        if mode != "run" and self.problem(self.run("run", source, args), want) is None:
            details += f"\n\nYour interpreter (`run`) gets this program right: the bug is in `{mode}`."
        if shrunk:
            details = "\n(This random program was reduced to the lines that matter.)" + details
        raise TestFailed(f"`{mode}`: {problem[1]}", details)

    def check(self, mode, source, args=(), title=None, quiet=False):
        """Runs a program and compares everything it does with the reference."""
        source = dedent(source)
        want = refvm.evaluate(source, args)
        problem = self.problem(self.run(mode, source, args), want)
        if problem:
            if title:
                self.log.info(title)
            self.fail_program(mode, source, args, want, problem)
        if title and not quiet:
            shown = f"trap: {want.trap}" if want.trap else ", ".join(want.lines[-4:])
            self.log.success(f"✓ {title}: {shown if len(shown) < 60 else shown[:57] + '...'}")

    def fuzz(self, mode, features, count=80, size=24, seconds=6.0, wrap=None, simple=False):
        """Random programs. A failing one is reduced before it's shown. With `simple`,
        they don't divide, shift or compare."""
        label = "straight-line programs" if not features else "programs"
        self.log.info(f"Running {count} random {label} with `{mode}`")
        start, done = time.monotonic(), 0
        for i in range(count):
            source, args, want = refvm.random_program(self.rng, features, self.rng.randint(4, size), simple=simple)
            if wrap:
                source = wrap(source)
                want = refvm.evaluate(source, args, 50_000_000)
            problem = self.problem(self.run(mode, source, args), want)
            if problem:
                self.reduce(mode, source, args, problem[0])
            done += 1
            if time.monotonic() - start > seconds:
                break
        self.log.success(f"✓ {done} random programs give the right results")

    def reduce(self, mode, source, args, kind):
        end = time.monotonic() + 8

        def failure(candidate):
            if not refvm.is_valid(candidate):
                return None
            try:
                want = refvm.evaluate(candidate, args, 200_000)
            except (refvm.TooLong, KeyError, IndexError):
                return None
            problem = self.problem(self.run(mode, candidate, args, timeout=2), want)
            return (want, problem) if problem and problem[0] == kind else None

        source = refvm.shrink(source, failure, lambda: time.monotonic() > end)
        found = failure(source)
        if found is None:  # doesn't fail every time
            want = refvm.evaluate(source, args, 50_000_000)
            raise TestFailed(f"`{mode}`: a random program fails, but not every time it runs. "
                             "Does your code read uninitialized memory or registers?",
                             self.listing(source, args) + "\n\nExpected stdout:\n" + "\n".join("    " + line for line in want.lines))
        self.fail_program(mode, source, args, *found, shrunk=True)

    # ---- machine code

    def can_probe(self):
        if not hasattr(Ctx, "_probe"):
            Ctx._probe = probe.available()
        if not Ctx._probe:
            self.log.plain("ptrace isn't available here: skipping the checks on your machine code")
        return Ctx._probe

    def check_wx(self, seen, source, args):
        if seen.writable:
            raise TestFailed("Your generated code was in memory that's writable and executable at the same time. "
                             "Map it readable and writable, copy the code, then switch it to readable and executable with mprotect",
                             self.listing(source, args))

    def trace(self, mode, source, args):
        cmd = self.command(mode, self.path(source), args)
        t = probe.Trace(cmd, cwd=self.repo).run()
        self.check_wx(t, source, args)
        return t

    def check_runs_generated(self, mode, source, args, at_least, title):
        """The program must run at least this many machine instructions from generated code."""
        if not self.can_probe():
            return
        source = dedent(source)
        t = self.trace(mode, source, args)
        if not t.mapped:
            raise TestFailed(f"`{mode}` never made any generated code executable (no anonymous mapping with PROT_EXEC)", self.listing(source, args))
        if t.steps == 0:
            raise TestFailed(f"`{mode}` made memory executable, but never ran the code in it", self.listing(source, args))
        if t.steps < at_least:
            raise TestFailed(f"Only {t.steps} machine instruction{'s' * (t.steps != 1)} ran from your generated code: this program needs at least {at_least}. "
                             "The generated code must do the work itself", self.listing(source, args))
        self.log.success(f"✓ {title} ({t.steps} machine instructions)")

    def check_never_compiles(self, source, args, why):
        if not self.can_probe():
            return
        source = dedent(source)
        if self.trace("tiered", source, args).mapped:
            raise TestFailed(f"`tiered` compiled code for this program, but {why}", self.listing(source, args))
        self.log.success(f"✓ Nothing was compiled: {why}")

    def check_hot(self, mode, source, args, title):
        """Most of a long run must be spent in generated code."""
        if not self.can_probe():
            return
        source = dedent(source)
        s = probe.sample(self.command(mode, self.path(source, "hot"), args), cwd=self.repo)
        self.check_wx(s, source, args)
        if s.finished and s.total < 10:
            last = self.last_error(self.run(mode, source, args, timeout=5))
            raise TestFailed(f"`{mode}` stopped early on a program that should run for a long time" + (f". The last line on stderr is: {last}" if last else ""),
                             self.listing(source, args))
        if not s.mapped:
            raise TestFailed(f"`{mode}` was still running this program after 6 seconds without any generated code", self.listing(source, args))
        if s.total == 0:
            self.log.plain("Couldn't sample the program counter: skipping this check")
            return
        share = 100 * s.inside // s.total
        if share < 50:
            raise TestFailed(f"Your program only spends {share}% of its time in generated code ({s.inside} of {s.total} samples of the program counter)",
                             self.listing(source, args))
        self.log.success(f"✓ {title}: {share}% of the time is spent in generated code")

    def cost(self, source, budgets):
        """Counts the machine instructions one iteration of a loop takes. r0 is the
        number of iterations."""
        if not self.can_probe():
            return
        source = dedent(source)
        few, many = (self.trace("jit", source, [n]).steps for n in (50, 150))
        if few == 0:
            raise TestFailed("`jit` didn't run any generated code", self.listing(source, [50]))
        per_iteration = (many - few) / 100
        if per_iteration > budgets:
            raise TestFailed(f"One iteration of this loop runs {per_iteration:g} machine instructions, but the budget is {budgets}", self.listing(source, [50]))
        self.log.success(f"✓ {per_iteration:g} machine instructions per iteration (budget: {budgets})")


# ---------------------------------------------------------------- interpreter


def constant_program(rng, value=None):
    r = rng.randint(0, 15)
    value = refvm.random_value(rng) if value is None else value
    return f"func main\n  const r{r}, {value}\n  ret r{r}\n"


def test_rc1(cx):
    for value in (42, -7, 0, refvm.MAX, refvm.MIN):
        cx.check("run", constant_program(cx.rng, value), title=f"Returning {value}")
    r = cx.rng.randint(1, 14)
    cx.check("run", f"""
        ; this program sets three registers

        func main
          const r{r}, 1      ; not this one
          const r{r + 1}, {cx.rng.randint(100, 999)} ; this one

          const r0, 3
          ret r{r + 1}
        """, title="Comments, blank lines and several registers")
    cx.check("run", "func main\n  const r1, 5\n  ret r2\n", title="Registers start at 0")


def binary(op, a, b):
    return f"func main\n  {op} r2, r0, r1\n  ret r2\n", [a, b]


# (op, a, b, what it checks)
EDGE_CASES = [
    ("add", refvm.MAX, 1, "overflow wraps around"),
    ("mul", 0x1234_5678_9ABC, 0x1234_5678, "multiplication wraps around"),
    ("div", -7, 2, "division rounds toward zero"),
    ("rem", -7, 2, "the remainder has the sign of the dividend"),
    ("div", refvm.MIN, -1, "MIN / -1 wraps around"),
    ("rem", refvm.MIN, -1, "MIN % -1 is 0"),
    ("shl", 3, 62, "shifting left"),
    ("shl", 5, 65, "only the low 6 bits of a shift count matter"),
    ("shr", -16, 2, "shifting right keeps the sign"),
    ("shr", -16, -62, "negative shift counts"),
    ("lt", -1, 1, "comparisons are signed"),
    ("le", 5, 5, "le on equal values"),
]


def test_ar2(cx):
    rng = cx.rng
    cx.check("run", *binary("add", rng.randint(1, 99), rng.randint(1, 99)), title="Adding main's arguments")
    for op, a, b, what in EDGE_CASES:
        cx.check("run", *binary(op, a, b), title=f"{op}: {what}")
    for op in refvm.OPS:
        for _ in range(3):
            a, b = refvm.random_value(rng), refvm.random_value(rng)
            if op in ("div", "rem") and b == 0:
                b = 3
            cx.check("run", *binary(op, a, b))
    cx.fuzz("run", set(), count=50)


TRIANGLE = """
    func main
      const r1, 0
    loop:
      jz r0, done
      add r1, r1, r0
      const r2, 1
      sub r0, r0, r2
      jmp loop
    done:
      ret r1
    """

COLLATZ = """
    ; how many steps until r0 reaches 1?
    func main
      const r1, 0
      const r2, 1
      const r3, 3
    loop:
      eq r4, r0, r2
      jnz r4, done
      add r1, r1, r2
      and r4, r0, r2
      jnz r4, odd
      shr r0, r0, r2
      jmp loop
    odd:
      mul r0, r0, r3
      add r0, r0, r2
      jmp loop
    done:
      ret r1
    """

PRIMES = """
    ; counts the primes below r0 by trial division
    func main
      const r1, 0
      const r2, 2
      const r3, 1
    next:
      lt r4, r2, r0
      jz r4, done
      const r5, 2
    divisor:
      mul r6, r5, r5
      lt r7, r2, r6
      jnz r7, prime
      rem r7, r2, r5
      jz r7, composite
      add r5, r5, r3
      jmp divisor
    prime:
      add r1, r1, r3
    composite:
      add r2, r2, r3
      jmp next
    done:
      ret r1
    """


def jump_checks(cx, mode):
    cx.check(mode, TRIANGLE, [cx.rng.randint(5, 100)], title="Triangle numbers")
    cx.check(mode, TRIANGLE, [0], title="A loop that doesn't run")
    cx.check(mode, COLLATZ, [cx.rng.randint(20, 500)], title="Collatz sequence")
    cx.check(mode, PRIMES, [cx.rng.randint(50, 300)], title="Counting primes")
    # Values where only the high half is set: jz and jnz must look at all 64 bits.
    for value in (1 << 32, -1, 0, refvm.MIN):
        cx.check(mode, "func main\n  const r1, 1\n  jnz r0, end\n  const r1, 2\nend:\n  ret r1\n", [value])
        cx.check(mode, "func main\n  const r1, 1\n  jz r0, end\n  const r1, 2\nend:\n  ret r1\n", [value])
    cx.log.success("✓ jz and jnz look at all 64 bits")


def test_br3(cx):
    jump_checks(cx, "run")
    cx.fuzz("run", {"jumps"}, count=60)


FIB = """
    func main
      call r1, fib, r0
      ret r1

    func fib
      const r1, 2
      lt r2, r0, r1
      jnz r2, base
      const r1, 1
      sub r2, r0, r1
      call r3, fib, r2
      sub r2, r2, r1
      call r4, fib, r2
      add r0, r3, r4
    base:
      ret r0
    """

EVEN_ODD = """
    ; even and odd call each other
    func even
      jz r0, yes
      const r1, 1
      sub r0, r0, r1
      call r0, odd, r0
      ret r0
    yes:
      const r0, 1
      ret r0

    func odd
      jz r0, no
      const r1, 1
      sub r0, r0, r1
      call r0, even, r0
      ret r0
    no:
      ret r0

    func main
      call r1, even, r0
      ret r1
    """

ARGUMENTS = """
    func digits
      const r4, 10
      mul r0, r0, r4
      add r0, r0, r1
      mul r0, r0, r4
      add r0, r0, r2
      mul r0, r0, r4
      add r0, r0, r3
      ret r0

    func main
      call r5, digits, r3, r1, r2, r0
      ret r5
    """

MISSING_ARGUMENTS = """
    func second
      const r5, 99
      ret r1

    func main
      const r1, 77
      const r2, 88
      call r5, second, r2
      ret r5
    """

CLEAN_REGISTERS = """
    func dirty
      add r0, r0, r9
      const r9, 1000
      add r15, r15, r9
      add r0, r0, r15
      ret r0

    func main
      const r9, 5
      const r15, 7
      call r1, dirty, r0
      call r2, dirty, r0
      add r1, r1, r2
      ret r1
    """

PRESERVED = """
    func clobber
""" + "".join(f"      const r{i}, -1\n" for i in range(16)) + """
      ret r0

    func main
""" + "".join(f"      const r{i}, {1 << i}\n" for i in range(1, 16)) + """
      call r0, clobber
""" + "".join(f"      add r0, r0, r{i}\n" for i in range(1, 16)) + """
      ret r0
    """

RECURSION = """
    ; r0 functions run at the same time, counting main
    func main
      const r1, 2
      sub r0, r0, r1
      call r1, down, r0
      ret r1

    func down
      const r1, 1
      jz r0, bottom
      sub r0, r0, r1
      call r2, down, r0
      add r1, r1, r2
    bottom:
      ret r1
    """


def call_checks(cx, mode):
    cx.check(mode, FIB, [cx.rng.randint(8, 15)], title="Fibonacci numbers")
    cx.check(mode, EVEN_ODD, [cx.rng.randint(5, 50)], title="Functions that call each other")
    cx.check(mode, ARGUMENTS, [cx.rng.randint(1, 9) for _ in range(4)], title="Four arguments")
    cx.check(mode, MISSING_ARGUMENTS, title="Missing arguments are 0")
    cx.check(mode, CLEAN_REGISTERS, [1], title="Every call starts with fresh registers")
    cx.check(mode, PRESERVED, title="A call doesn't change its caller's registers")
    cx.check(mode, RECURSION, [5000], title="5,000 nested calls")


def test_cl4(cx):
    call_checks(cx, "run")
    cx.fuzz("run", {"jumps", "calls"}, count=60)


SIEVE = """
    memory 1000

    ; prints the primes below r0
    func main
      const r1, 1
      const r2, 2
    next:
      lt r3, r2, r0
      jz r3, done
      load r3, r2
      jnz r3, skip
      print r2
      mul r4, r2, r2
    mark:
      lt r5, r4, r0
      jz r5, skip
      store r4, r1
      add r4, r4, r2
      jmp mark
    skip:
      add r2, r2, r1
      jmp next
    done:
      ret r2
    """

SHARED_MEMORY = """
    memory 4

    func bump
      load r1, r0
      const r2, 5
      add r1, r1, r2
      store r0, r1
      ret r1

    func main
      const r1, 3
      call r2, bump, r1
      call r2, bump, r1
      load r3, r1
      load r4, r0
      print r4
      ret r3
    """

PRINT_ORDER = """
    func show
      print r0
      ret r0

    func main
      const r1, 11
      const r2, 22
      const r9, 99
      const r14, 1414
      print r1
      call r3, show, r2
      print r9
      print r14
      add r1, r1, r9
      add r1, r1, r14
      ret r1
    """


def memory_checks(cx, mode):
    cx.check(mode, SIEVE, [cx.rng.randint(60, 200)], title="Sieve of Eratosthenes")
    cx.check(mode, SHARED_MEMORY, title="Functions share memory, which starts at 0")
    cx.check(mode, PRINT_ORDER, title="Printing keeps registers intact")


LATE_TRAP = """
    memory 8
    func inner
      print r0
      div r2, r0, r1
      print r2
      ret r2

    func main
      const r3, 1
      print r3
      call r4, inner, r0, r1
      print r4
      ret r4
    """


def trap_checks(cx, mode):
    cx.check(mode, *binary("div", 5, 0), title="Dividing by zero")
    cx.check(mode, *binary("rem", refvm.MIN, 0), title="Remainder of a division by zero")
    cx.check(mode, *binary("div", refvm.MIN, -1), title="MIN / -1 doesn't trap")
    cx.check(mode, "func main\n  const r1, 0\n  div r2, r0, r1\n  ret r0\n", [3], title="Dividing by zero traps even if the result isn't used")
    cx.check(mode, LATE_TRAP, [7, 0], title="A trap stops the program, but keeps what it printed")
    cx.check(mode, LATE_TRAP, [7, 2], title="The same program without the trap")
    load = "memory 10\nfunc main\n  load r1, r0\n  ret r1\n"
    store = "memory 10\nfunc main\n  store r0, r0\n  load r1, r0\n  ret r1\n"
    cx.check(mode, store, [9], title="Storing at the last index")
    for index in (10, -1, 1 << 32, (1 << 61) + 1, refvm.MIN):
        cx.check(mode, load, [index], title=f"Loading at index {index}")
        cx.check(mode, store, [index])
    cx.check(mode, "func main\n  load r1, r0\n  ret r1\n", [0], title="Loading without any memory")
    cx.check(mode, RECURSION, [10_000], title="10,000 functions running at once")
    cx.check(mode, RECURSION, [10_001], title="10,001 functions running at once")


def test_mm5(cx):
    memory_checks(cx, "run")
    trap_checks(cx, "run")
    cx.fuzz("run", {"jumps", "calls", "memory", "print", "traps"}, count=60)


# ---------------------------------------------------------------- compiler


def test_xm6(cx):
    for value in (42, -1, 0, 1 << 31, 1 << 32, 0x7FFF_0000_FFFF, refvm.MAX, refvm.MIN, refvm.random_value(cx.rng)):
        cx.check("jit", constant_program(cx.rng, value), title=f"Returning {value}")
    cx.check_runs_generated("jit", constant_program(cx.rng, 42), [], 1, "The constant comes from your generated code")


def test_sa7(cx):
    rng = cx.rng
    cx.check("jit", *binary("add", rng.randint(1, 99), rng.randint(1, 99)), title="Adding main's arguments")
    cx.check("jit", *binary("sub", rng.randint(1, 99), rng.randint(100, 199)), title="Subtracting them")
    cx.check("jit", "func main\n  mov r9, r3\n  ret r9\n", [1, 2, 3, 4], title="Copying the fourth argument")
    cx.check("jit", "func main\n  add r9, r3, r15\n  ret r9\n", [1], title="Missing arguments and other registers are 0")
    for op, a, b, what in EDGE_CASES:
        if op in refvm.SIMPLE:
            cx.check("jit", *binary(op, a, b), title=f"{op}: {what}")
    # Instructions that read and write the same register.
    for op in refvm.SIMPLE:
        a, b = rng.randint(1, 1000), rng.choice([-1, 1]) * rng.randint(1, 1000)
        for d, x, y in ((0, 0, 1), (1, 0, 1), (0, 0, 0), (0, 1, 1), (2, 1, 0)):
            source = f"func main\n  {op} r{d}, r{x}, r{y}\n  const r3, 1000003\n  mul r0, r0, r3\n  add r0, r0, r1\n  mul r0, r0, r3\n  add r0, r0, r2\n  ret r0\n"
            cx.check("jit", source, [a, b])
    cx.log.success("✓ Every instruction works when its registers overlap")
    cx.fuzz("jit", set(), count=100, size=50, simple=True)
    chain = "".join(f"  {rng.choice(['add', 'sub', 'xor', 'mul'])} r{(i + 2) % 16}, r{(i + 1) % 16}, r{i % 16}\n" for i in range(60))
    cx.check_runs_generated("jit", f"func main\n{chain}  ret r{61 % 16}\n", [rng.randint(2, 99), rng.randint(2, 99)], 60,
                            "60 arithmetic instructions run in your generated code")


def test_jc7(cx):
    rng = cx.rng
    for op, a, b, what in EDGE_CASES:
        if op not in refvm.SIMPLE:
            cx.check("jit", *binary(op, a, b), title=f"{op}: {what}")
    # Instructions that read and write the same register.
    for op in refvm.OPS:
        a, b = rng.randint(-1000, 1000), rng.choice([-1, 1]) * rng.randint(1, 70)
        for d, x, y in ((0, 0, 1), (1, 0, 1), (0, 0, 0), (0, 1, 1), (2, 1, 0)):
            values = {0: a or 1, 1: b}
            source = f"func main\n  {op} r{d}, r{x}, r{y}\n  shl r3, r0, r2\n  xor r3, r3, r1\n  add r3, r3, r{d}\n  ret r3\n"
            cx.check("jit", source, [values[0], values[1]])
    cx.log.success("✓ Every instruction works when its registers overlap")
    cx.fuzz("jit", set(), count=100, size=50)


HOT_LOOP = """
    func main
      const r2, 1
    loop:
      add r1, r1, r0
      xor r3, r3, r1
      sub r0, r0, r2
      jnz r0, loop
      add r1, r1, r3
      ret r1
    """


def far_jumps(rng):
    """Jumps over more code than an 8-bit offset (or a 16-bit one) can cross."""
    def filler(n):
        return "".join(f"  {rng.choice(['add', 'xor', 'sub'])} r{rng.randint(3, 9)}, r{rng.randint(3, 9)}, r{rng.randint(0, 9)}\n" for _ in range(n))
    return (f"func main\n  const r1, 4\n  const r2, 1\nloop:\n  jz r0, skip\n{filler(400)}skip:\n{filler(9000)}  sub r1, r1, r2\n  mov r0, r1\n"
            f"  jnz r1, loop\n{''.join(f'  add r3, r3, r{i}{chr(10)}' for i in range(4, 10))}  ret r3\n")


def test_jb8(cx):
    jump_checks(cx, "jit")
    cx.check("jit", far_jumps(cx.rng), [cx.rng.randint(0, 1)], title="Jumping over thousands of instructions")
    cx.fuzz("jit", {"jumps"}, count=100, size=36)
    cx.check_hot("jit", HOT_LOOP, [10**13], "A long loop")


def test_jf9(cx):
    call_checks(cx, "jit")
    cx.fuzz("jit", {"jumps", "calls"}, count=100, size=36)
    cx.check_hot("jit", FIB, [70], "Fibonacci numbers")


FILL = """
    memory 256
    func main
      const r1, 1
      const r2, 255
    loop:
      and r3, r0, r2
      load r4, r3
      add r4, r4, r0
      store r3, r4
      sub r0, r0, r1
      jnz r0, loop
      ret r4
    """


SWAP = """
    memory 2
    func main
      const r2, 1
      store r3, r0
      store r2, r1
      load r4, r3
      load r5, r2
      store r3, r5
      store r2, r4
      load r0, r3
      ret r0
    """

SHARED_CELL = """
    memory 4

    func bump
      load r1, r0
      const r2, 5
      add r1, r1, r2
      store r0, r1
      ret r1

    func main
      const r1, 3
      call r2, bump, r1
      call r2, bump, r1
      load r3, r1
      load r4, r0
      add r3, r3, r4
      ret r3
    """

COUNT_PRIMES = """
    memory 1000

    ; counts the primes below r0 with a sieve
    func main
      const r1, 1
      const r2, 2
    next:
      lt r3, r2, r0
      jz r3, done
      load r3, r2
      jnz r3, skip
      add r6, r6, r1
      mul r4, r2, r2
    mark:
      lt r5, r4, r0
      jz r5, skip
      store r4, r1
      add r4, r4, r2
      jmp mark
    skip:
      add r2, r2, r1
      jmp next
    done:
      ret r6
    """


def test_lm9(cx):
    cx.check("jit", SWAP, [cx.rng.randint(1, 99), cx.rng.randint(100, 199)], title="Swapping two cells")
    cx.check("jit", SHARED_CELL, title="Functions share memory, which starts at 0")
    cx.check("jit", COUNT_PRIMES, [cx.rng.randint(60, 1000)], title="Counting primes with a sieve")
    cx.fuzz("jit", {"jumps", "calls", "memory"}, count=100, size=36)
    cx.check_hot("jit", FILL, [10**13], "A loop over memory")


def test_hp1(cx):
    memory_checks(cx, "jit")
    # A stack that's only aligned by luck breaks when the frame size changes.
    for used in range(0, 16):
        regs = "".join(f"  const r{i}, {i * 3}\n  add r0, r0, r{i}\n" for i in range(1, used + 1))
        keep = "".join(f"  add r0, r0, r{i}\n" for i in range(1, used + 1))
        source = f"func f\n{regs}  print r0\n{keep}  ret r0\nfunc main\n  print r0\n  call r1, f, r0\n  print r1\n  ret r0\n"
        cx.check("jit", source, [used])
        if used % 5 < 2 and cx.can_probe() and cx.trace("jit", source, [used]).misaligned:
            raise TestFailed("Your generated code called a function outside of it while the stack pointer wasn't a multiple of 16. "
                             "It may work now, but the calling convention requires it, and other helpers will crash", cx.listing(source, [used]))
    cx.log.success("✓ Printing works from every kind of stack frame")
    cx.fuzz("jit", {"jumps", "calls", "memory", "print"}, count=100, size=36)


def test_tp2(cx):
    trap_checks(cx, "jit")
    cx.fuzz("jit", {"jumps", "calls", "memory", "print", "traps"}, count=120, size=36)


# ---------------------------------------------------------------- optimizer

ALL = {"jumps", "calls", "memory", "print", "traps"}

BUSY = """
    func helper
      add r5, r0, r1
      mul r0, r5, r5
      ret r0

    func main
""" + "".join(f"      const r{i}, {i * i + 1}\n" for i in range(1, 16)) + """
    loop:
""" + "".join(f"      add r{i}, r{i}, r{i % 15 + 1}\n" for i in range(1, 15)) + """
      call r7, helper, r3, r9
      xor r8, r8, r7
      const r15, 1
      sub r0, r0, r15
      jnz r0, loop
""" + "".join(f"      xor r1, r1, r{i}\n" for i in range(2, 16)) + """
      ret r1
    """

FOUR_REGISTERS = """
    func main
      const r2, 1
      const r3, 3
    loop:
      add r1, r1, r0
      xor r1, r1, r3
      sub r0, r0, r2
      jnz r0, loop
      ret r1
    """


def test_ra3(cx):
    cx.check("jit", BUSY, [cx.rng.randint(3, 20)], title="All 16 registers in use, with calls in the loop")
    cx.fuzz("jit", ALL, count=100, size=40)
    cx.log.info("Counting the machine instructions in a loop of 4 bytecode instructions")
    cx.cost(FOUR_REGISTERS, 8)


COUNT_UP = """
    func main
      const r2, 1
    loop:
      add r1, r1, r2
      lt r4, r1, r0
      jnz r4, loop
      ret r1
    """

FUSION_TRAPS = [
    ("The comparison's result is used again later", """
        func main
          lt r2, r0, r1
          jnz r2, less
          const r3, 100
          add r2, r2, r3
          ret r2
        less:
          const r3, 10
          add r2, r2, r3
          ret r2
        """, [(1, 2), (2, 1), (2, 2)]),
    ("The comparison overwrites one of its operands", """
        func main
          lt r0, r0, r1
          jz r0, no
          add r0, r0, r1
        no:
          ret r0
        """, [(1, 2), (2, 1), (0, 5), (-3, 0)]),
    ("Another path jumps between the comparison and the branch", """
        func main
          mov r2, r1
          jnz r1, middle
          eq r2, r0, r1
        middle:
          jnz r2, yes
          const r3, 5
          ret r3
        yes:
          const r3, 6
          ret r3
        """, [(0, 0), (1, 0), (1, 1), (0, 1)]),
    ("An operand changes between the comparison and the branch", """
        func main
          lt r2, r0, r1
          mov r0, r1
          jnz r2, yes
          const r3, 5
          ret r3
        yes:
          const r3, 6
          ret r3
        """, [(1, 2), (2, 1)]),
]


def test_cb4(cx):
    for title, source, argument_lists in FUSION_TRAPS:
        for args in argument_lists:
            cx.check("jit", source, args)
        cx.log.success(f"✓ {title}")
    for op in refvm.COMPARISONS:
        for jump in ("jz", "jnz"):
            source = f"func main\n  {op} r2, r0, r1\n  {jump} r2, yes\n  const r3, 5\n  ret r3\nyes:\n  const r3, 6\n  ret r3\n"
            for args in ((1, 2), (2, 1), (-1, 1), (3, 3)):
                cx.check("jit", source, args)
    cx.log.success("✓ Every comparison works with jz and jnz")
    cx.fuzz("jit", ALL, count=100, size=40)
    cx.log.info("Counting the machine instructions in a loop that ends with lt and jnz")
    cx.cost(COUNT_UP, 4)


FOLDING = [
    ("Folding wraps around", f"func main\n  const r1, {refvm.MAX}\n  const r2, 1\n  add r1, r1, r2\n  ret r1\n"),
    ("Folding MIN / -1", f"func main\n  const r1, {refvm.MIN}\n  const r2, -1\n  div r3, r1, r2\n  rem r4, r1, r2\n  add r3, r3, r4\n  ret r3\n"),
    ("A constant division by zero still traps", "func main\n  const r1, 5\n  print r1\n  const r2, 0\n  div r3, r1, r2\n  ret r1\n"),
    ("A constant bad index still traps", "memory 4\nfunc main\n  const r1, 4\n  load r3, r1\n  ret r1\n"),
    ("Constants that change in a loop", """
        func main
          const r1, 1
          const r3, 4
        loop:
          mul r2, r3, r1
          add r4, r4, r2
          const r5, 1
          const r1, 7
          sub r3, r3, r5
          jnz r3, loop
          ret r4
        """),
    ("Constants that depend on the path", """
        func main
          const r1, 10
          jz r0, join
          const r1, 20
        join:
          add r2, r1, r1
          ret r2
        """),
]

CONSTANTS_IN_LOOP = """
    func main
    loop:
      const r2, 5
      const r3, 8
      mul r4, r2, r3
      add r1, r1, r4
      const r5, 1
      sub r0, r0, r5
      const r6, 0
      ne r7, r0, r6
      jnz r7, loop
      ret r1
    """

BENCHMARKS = [("A loop with constants", CONSTANTS_IN_LOOP), ("Counting primes", PRIMES), ("Fibonacci numbers", FIB), ("Filling memory", FILL)]
SPEEDUP = 2.0


def best_time(cx, mode, path, args, runs):
    best = None
    for _ in range(runs):
        start = time.perf_counter()
        p = subprocess.run(cx.command(mode, path, args), cwd=cx.repo, stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        elapsed = time.perf_counter() - start
        best = elapsed if best is None else min(best, elapsed)
    return best, p.stdout


def speedup(cx, name, source):
    """How many times faster `jit` is than `run`, on enough work to measure."""
    source = dedent(source)
    path = cx.path(source, "benchmark")
    startup, _ = best_time(cx, "run", path, [1], 3)
    n, grow = (22, lambda n: n + 2) if source.count("fib") else (10_000, lambda n: n * 3)
    while True:
        slow, slow_out = best_time(cx, "run", path, [n], 1)
        if slow - startup > 0.08:
            break
        n = grow(n)
    # Interleaved runs, keeping the best ones: noise only ever slows things down.
    fast = None
    for _ in range(3):
        elapsed, out = best_time(cx, "jit", path, [n], 1)
        if out != slow_out:
            raise TestFailed(f"`run` and `jit` print different results: {slow_out.decode(errors='replace').strip()} and {out.decode(errors='replace').strip()}",
                             cx.listing(source, [n]))
        fast = elapsed if fast is None else min(fast, elapsed)
        slow = min(slow, best_time(cx, "run", path, [n], 1)[0])
    return (slow - startup) / max(fast - startup, 0.0005)


def test_kf5(cx):
    for title, source in FOLDING:
        cx.check("jit", source, title=title)
    cx.check("jit", FOLDING[-1][1], [1])
    big = [1 << 31, -(1 << 31) - 1, 1 << 32, 4095, 4096, -4096, 127, 128, refvm.MAX, refvm.MIN, 0, 1, -1, 64, 1 << 40]
    for op in refvm.OPS:
        for value in big:
            if op in ("div", "rem") and value == 0:
                continue
            for expression in ("r0, r1", "r1, r0"):
                a = cx.rng.randint(1, 1000) * cx.rng.choice([1, -1])
                cx.check("jit", f"func main\n  const r1, {value}\n  {op} r2, {expression}\n  ret r2\n", [a])
    cx.log.success("✓ Every instruction works with small and large constants on either side")
    cx.fuzz("jit", ALL, count=100, size=40)
    cx.log.info("Counting the machine instructions in a loop of 9 bytecode instructions")
    cx.cost(CONSTANTS_IN_LOOP, 5)
    if os.environ.get("JIT_TESTER_NO_TIMING"):
        return
    cx.log.info(f"Timing `jit` against `run`: it must be at least {SPEEDUP:g} times as fast")
    for name, source in BENCHMARKS:
        ratio = 0
        for _ in range(3):  # a slow measurement gets another chance
            ratio = max(ratio, speedup(cx, name, source))
            if ratio >= SPEEDUP:
                break
        if ratio < SPEEDUP:
            raise TestFailed(f"{name}: `jit` is only {ratio:.1f} times faster than `run`", cx.listing(dedent(source), []))
        cx.log.success(f"✓ {name}: {ratio:.1f} times faster")


# ---------------------------------------------------------------- tiers


HOT_FUNCTION = """
    ; a small function that gets called a lot
    func work
      const r2, 1
      const r3, 300
    loop:
      add r1, r1, r3
      xor r1, r1, r0
      sub r3, r3, r2
      jnz r3, loop
      ret r1

    func main
      const r2, 1
    loop:
      call r3, work, r0
      add r1, r1, r3
      sub r0, r0, r2
      jnz r0, loop
      ret r1
    """

COLD = """
    func work
      const r2, 3
      mul r0, r0, r2
      ret r0

    func main
      const r2, 1
    loop:
      call r3, work, r0
      add r1, r1, r3
      sub r0, r0, r2
      jnz r0, loop
      ret r1
    """

HOT_TRAP = """
    ; divides by r0 - 1000, which is 0 in the end
    func risky
      const r1, 1000
      sub r1, r0, r1
      const r2, 1000000
      div r0, r2, r1
      ret r0

    func main
      const r2, 1
    loop:
      call r3, risky, r0
      add r1, r1, r3
      const r4, 63
      and r4, r0, r4
      jnz r4, quiet
      print r1
    quiet:
      sub r0, r0, r2
      jnz r0, loop
      ret r1
    """


def make_hot(source):
    """Turns a random program into one that calls its old main 1,200 times."""
    source = re.sub(r"^func main$", "func body", source, flags=re.M)
    return source + dedent("""
        func main
          const r8, 1200
          const r9, 1
        loop:
          call r10, body, r0, r1, r2, r3
          add r7, r7, r10
          add r0, r0, r8
          sub r8, r8, r9
          jnz r8, loop
          ret r7
        """)


def test_hc6(cx):
    for title, source, args in (("Fibonacci numbers", FIB, [18]), ("Counting primes", PRIMES, [200]), ("Sieve of Eratosthenes", SIEVE, [100]), ("A hot function", HOT_FUNCTION, [1500])):
        cx.check("tiered", source, args, title=title)
    cx.check("tiered", HOT_TRAP, [3000], title="A trap in a function that got compiled")
    cx.check("tiered", RECURSION, [10_000], title="10,000 functions running at once, interpreted and compiled")
    cx.check("tiered", RECURSION, [10_001], title="10,001 functions running at once, interpreted and compiled")
    cx.log.info("Making random programs hot by calling them 1,200 times")
    cx.fuzz("tiered", {"calls", "memory", "print", "jumps"}, count=25, size=9, seconds=5, wrap=make_hot)
    cx.check_never_compiles(COLD, [900], "`work` is only called 900 times")
    cx.check_hot("tiered", HOT_FUNCTION, [10**11], "A function called over and over")


OSR_STATE = """
    ; every register is live when the loop gets hot
    memory 8
    func main
""" + "".join(f"      const r{i}, {i * 1001}\n" for i in range(1, 15)) + """
      const r15, 1
    loop:
      add r1, r1, r14
""" + "".join(f"      xor r{i}, r{i}, r{i - 1}\n" for i in range(2, 15)) + """
      sub r0, r0, r15
      jnz r0, loop
""" + "".join(f"      print r{i}\n" for i in range(1, 16)) + """
      ret r1
    """

OSR_NESTED = """
    func main
      const r9, 1
      const r7, 12345
    outer:
      const r1, 150
    inner:
      add r2, r2, r1
      xor r2, r2, r7
      sub r1, r1, r9
      jnz r1, inner
      add r3, r3, r2
      sub r0, r0, r9
      jnz r0, outer
      print r7
      print r2
      ret r3
    """

OSR_IN_CALLS = """
    ; a hot loop three calls deep, then a trap
    memory 4
    func spin
      const r2, 1
      mov r5, r1
    loop:
      add r3, r3, r0
      sub r0, r0, r2
      jnz r0, loop
      div r3, r3, r5
      ret r3

    func middle
      const r9, 9
      call r2, spin, r0, r1
      print r9
      add r2, r2, r9
      ret r2

    func main
      const r8, 8
      call r2, middle, r0, r1
      print r8
      ret r2
    """


def deep_loop(running):
    """A loop that gets hot while `running` functions are running, none of which
    is called often enough to be compiled itself."""
    left, names, source = running - 2, [], ""
    while left:
        names.append((f"down{len(names)}", min(left, 900)))
        left -= names[-1][1]
    for (name, _), (following, depth) in zip(names, names[1:] + [("spin", 12_000)]):
        source += (f"func {name}\n  const r1, 1\n  sub r0, r0, r1\n  jz r0, last\n  call r2, {name}, r0\n  ret r2\n"
                   f"last:\n  const r0, {depth}\n  call r2, {following}, r0\n  ret r2\n\n")
    return (f"; {running} functions are running during the loop in `spin`\nfunc main\n  const r0, {names[0][1]}\n  call r1, {names[0][0]}, r0\n  ret r1\n\n"
            "func spin\n  const r2, 1\nloop:\n  add r1, r1, r0\n  sub r0, r0, r2\n  jnz r0, loop\n  ret r1\n\n" + source)


def test_os7(cx):
    cx.check("tiered", TRIANGLE, [50_000], title="Triangle numbers")
    cx.check("tiered", OSR_STATE, [15_000], title="All 16 registers move to compiled code")
    cx.check("tiered", OSR_NESTED, [300], title="Nested loops")
    cx.check("tiered", OSR_IN_CALLS, [30_000, 3], title="A hot loop inside nested calls")
    cx.check("tiered", OSR_IN_CALLS, [30_000, 0], title="... which traps after it got compiled")
    cx.check("tiered", deep_loop(10_000), title="A hot loop while 10,000 functions are running")
    cx.check("tiered", COLLATZ, [97], title="A program that stays cold")
    cx.check_never_compiles(TRIANGLE, [9_000], "its loop only runs 9,000 times")
    cx.check_hot("tiered", HOT_LOOP, [10**13], "One long loop in main")


STAGES = {
    "rc1": test_rc1, "ar2": test_ar2, "br3": test_br3, "cl4": test_cl4, "mm5": test_mm5,
    "xm6": test_xm6, "sa7": test_sa7, "jc7": test_jc7, "jb8": test_jb8, "jf9": test_jf9, "lm9": test_lm9, "hp1": test_hp1, "tp2": test_tp2,
    "ra3": test_ra3, "cb4": test_cb4, "kf5": test_kf5, "hc6": test_hc6, "os7": test_os7,
}


def run_stage(case, repo, rng, tmp):
    log = Logger(case["tester_log_prefix"])
    log.info(f"Running tests for {case['title']}")
    test = STAGES.get(case["slug"])
    if test is None:
        log.error(f'This tester doesn\'t know about stage "{case["slug"]}"')
        log.error("Test failed")
        return False
    try:
        test(Ctx(log, repo, rng, case["slug"], tmp))
    except TestFailed as e:
        log.error(str(e))
        if e.details:
            log.plain(e.details)
        log.error("Test failed")
        return False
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
    with tempfile.TemporaryDirectory(prefix="opencrafters-jit-compiler-") as tmp:
        for i, case in enumerate(cases):
            if i:
                print(flush=True)
            if not run_stage(case, os.path.abspath(repo), rng, tmp):
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
