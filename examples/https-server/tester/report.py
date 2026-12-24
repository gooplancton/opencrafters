"""Log output in the style of CodeCrafters' tester-utils."""

import threading

YELLOW, BLUE, GREEN, RED, RESET = "\033[33m", "\033[94m", "\033[92m", "\033[91m", "\033[0m"
lock = threading.Lock()


def write(line):
    with lock:
        print(line, flush=True)


class TestFailed(Exception):
    def __init__(self, message, details=""):
        super().__init__(message)
        self.details = details  # printed without the error color


class Logger:
    def __init__(self, prefix):
        self.prefix = prefix

    def _log(self, color, msg):
        for line in str(msg).split("\n"):
            write(f"{YELLOW}[{self.prefix}]{RESET} {color}{line}{RESET if color else ''}")

    def info(self, msg):
        self._log(BLUE, msg)

    def success(self, msg):
        self._log(GREEN, msg)

    def error(self, msg):
        self._log(RED, msg)

    def plain(self, msg):
        self._log("", msg)


def hexdump(data, limit=96):
    lines = [f"  {i:04x}  {data[i:i + 16].hex(' ')}" for i in range(0, min(len(data), limit), 16)]
    if len(data) > limit:
        lines.append(f"  ... ({len(data) - limit} more bytes)")
    return "\n".join(lines) or "  (nothing)"


def compare(expected, received):
    return f"Expected: {expected.hex() if isinstance(expected, bytes) else expected}\nReceived: {received.hex() if isinstance(received, bytes) else received}"
