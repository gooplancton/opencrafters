"""Runs the player's program and exchanges JSON messages with it, one per line."""

import json
import os
import select
import subprocess
import sys
import threading

YELLOW, BLUE, GREEN, RED, RESET = "\033[33m", "\033[94m", "\033[92m", "\033[91m", "\033[0m"
TIMEOUT = 10
MAX_STDERR_LINES = 60


class TestFailed(Exception):
    pass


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


class Player:
    def __init__(self, log, repo, command):
        self.log = log
        log.info(f"$ ./your_program.sh {command}")
        self.proc = subprocess.Popen([os.path.join(repo, "your_program.sh"), command], cwd=repo,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.buffer = b""
        self.history = []  # the last (message, reply) pairs, as text
        self.reader = threading.Thread(target=self._stderr, daemon=True)
        self.reader.start()

    def _stderr(self):
        for n, line in enumerate(self.proc.stderr):
            if n < MAX_STDERR_LINES:
                print(f"{YELLOW}[your_program]{RESET} {line.decode(errors='replace').rstrip()}", flush=True)
            elif n == MAX_STDERR_LINES:
                print(f"{YELLOW}[your_program]{RESET} (more output on stderr isn't shown)", flush=True)

    def recent(self, n=4):
        lines = []
        for sent, got in self.history[-n:]:
            lines += [f"  > {shorten(sent)}", f"  < {shorten(got)}"]
        return "The last messages (> from the tester, < from your program):\n" + "\n".join(lines) if lines else ""

    def fail(self, problem):
        raise TestFailed(problem + ("\n" + self.recent() if self.history else ""))

    def ask(self, message):
        text = json.dumps(message)
        self.history.append((text, "(no reply)"))
        del self.history[:-6]
        try:
            self.proc.stdin.write(text.encode() + b"\n")
            self.proc.stdin.flush()
        except BrokenPipeError:
            self._gone()
        while b"\n" not in self.buffer:
            if not select.select([self.proc.stdout], [], [], TIMEOUT)[0]:
                self.fail(f"Your program didn't reply within {TIMEOUT} seconds. Print one line for every message, and flush stdout")
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                self._gone()
            self.buffer += chunk
        line, self.buffer = self.buffer.split(b"\n", 1)
        line = line.decode(errors="replace").strip()
        self.history[-1] = (text, line)
        try:
            reply = json.loads(line)
        except ValueError:
            self.fail("Your program's reply isn't valid JSON")
        if not isinstance(reply, dict):
            self.fail("Expected a JSON object, like {\"bid\": 99}")
        return reply

    def _gone(self):
        try:
            code = self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.fail("Your program closed its stdout")
        self.reader.join(timeout=1)
        self.fail(f"Your program exited with code {code} instead of replying. It must keep running until its input ends")

    def close(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.reader.join(timeout=1)


def shorten(text, n=230):
    return text if len(text) <= n else text[: n - 3] + "..."


def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def show(x):
    return "null" if x is None else f"{x:g}" if isinstance(x, float) and abs(x) < 1e5 else f"{x:.2f}" if isinstance(x, float) else json.dumps(x)


def expect(player, reply, want, tolerance=1e-6, why=""):
    """Compares the fields of a reply. `why` explains the first difference."""
    for key, value in want.items():
        if key not in reply:
            player.fail(f'The reply has no "{key}" (expected {show(value)})')
        got = reply[key]
        same = got is None if value is None else is_number(got) and abs(got - value) <= tolerance
        if not same:
            player.fail(f'Expected "{key}" to be {show(value)}, got {show(got)}{why}')
