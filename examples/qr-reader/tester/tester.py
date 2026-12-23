#!/usr/bin/env python3
"""Tester for "Build your own QR code reader".

Implements the CodeCrafters tester protocol: reads CODECRAFTERS_REPOSITORY_DIR
and CODECRAFTERS_TEST_CASES_JSON, runs the listed stages in order, stops at the
first failure and exits non-zero if any stage failed.

Every run generates new random symbols (qr.py) and images (render.py). They're
written to $TMPDIR/opencrafters-qr-reader/<stage>/ so you can look at them
after a failure. Set OPENCRAFTERS_SEED to get the same images every time.
"""

import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from qr import ALPHANUMERIC, FORMAT_WORDS, LEVELS, Symbol, data_capacity, format_positions, segments_fit, syndromes  # noqa: E402
from render import Photo, flat, pgm, project  # noqa: E402

YELLOW, BLUE, GREEN, RED, RESET = "\033[33m", "\033[94m", "\033[92m", "\033[91m", "\033[0m"
TIMEOUT = 10
MAX_LOGGED_LINES = 60


class TestFailed(Exception):
    def __init__(self, message, details=""):
        super().__init__(message)
        self.details = details  # printed without the error color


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


class Harness:
    def __init__(self, log, repo_dir, stage_slug, rng):
        self.log, self.repo_dir, self.rng = log, repo_dir, rng
        self.workdir = os.path.join(tempfile.gettempdir(), "opencrafters-qr-reader", stage_slug)
        shutil.rmtree(self.workdir, ignore_errors=True)
        os.makedirs(self.workdir)
        self.files = 0

    def write(self, data):
        self.files += 1
        path = os.path.join(self.workdir, f"{self.files:02}.pgm")
        with open(path, "wb") as f:
            f.write(data)
        return path

    def run(self, command, path):
        """Runs the program and returns (exit code, stdout as bytes)."""
        self.log.plain(f"$ ./your_program.sh {command} {path}")
        try:
            proc = subprocess.run(["./your_program.sh", command, path], cwd=self.repo_dir, capture_output=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            raise TestFailed(f"Your program didn't finish within {TIMEOUT} seconds")
        logged = (proc.stdout + proc.stderr).decode("utf-8", "replace").splitlines()
        for line in logged[:MAX_LOGGED_LINES]:
            print(f"{YELLOW}[your_program]{RESET} {line}", flush=True)
        if len(logged) > MAX_LOGGED_LINES:
            print(f"{YELLOW}[your_program]{RESET} ... ({len(logged) - MAX_LOGGED_LINES} more lines)", flush=True)
        return proc.returncode, proc.stdout

    def lines(self, command, path, hint=""):
        code, stdout = self.run(command, path)
        if code != 0:
            raise TestFailed(f"Expected exit code 0, got {code}", hint)
        actual = [line.rstrip() for line in stdout.decode("utf-8", "replace").split("\n")]
        while actual and not actual[-1]:
            actual.pop()
        return actual

    def expect_lines(self, command, path, expected, hint=""):
        actual = self.lines(command, path, hint)
        for i, want in enumerate(expected):
            if i >= len(actual):
                raise TestFailed(f"Expected {len(expected)} lines, got {len(actual)}. Missing line {i + 1}:\n  {want}", hint)
            if actual[i] != want:
                raise TestFailed(f"Line {i + 1} is wrong.\nExpected: {want!r}\nReceived: {actual[i]!r}", hint)
        if len(actual) > len(expected):
            raise TestFailed(f"Expected {len(expected)} lines, got {len(actual)}. Unexpected line {len(expected) + 1}:\n  {actual[len(expected)]}", hint)
        self.log.success(f"✓ {'; '.join(expected)}" if len(expected) <= 3 else f"✓ All {len(expected)} lines match")

    def expect_failure(self, command, path, why):
        code, _ = self.run(command, path)
        if code == 0:
            raise TestFailed(f"Expected a non-zero exit code ({why}), got 0")
        self.log.success(f"✓ Received exit code {code}")

    # ------------------------------------------------ expectations about symbols

    def expect_grid(self, command, path, symbol, grid):
        """Compares a printed module grid, and points at the first difference."""
        actual = self.lines(command, path)
        n, want = symbol.size, ["".join(".#"[v] for v in row) for row in grid]
        if len(actual) != n or any(len(line) != n for line in actual):
            widths = sorted({len(line) for line in actual})
            raise TestFailed(f"Expected {n} rows of {n} characters, got {len(actual)} rows "
                             f"{'of ' + ' or '.join(map(str, widths[:4])) + ' characters' if widths else ''}".rstrip())
        bad = [(r, c) for r in range(n) for c in range(n) if actual[r][c] != want[r][c]]
        if bad:
            r, c = bad[0]
            details = [f"{'Expected':<{n}}   Received"]
            details += [f"{w}   {''.join(f'{RED}{b}{RESET}' if a != b else b for a, b in zip(w, g))}" for w, g in zip(want, actual)]
            raise TestFailed(f"{len(bad)} of {n * n} modules are wrong. The first one is at row {r}, column {c} "
                             f"({symbol.kind[r][c] or 'data'}): expected {want[r][c]!r}, got {actual[r][c]!r}", "\n".join(details))
        self.log.success(f"✓ All {n}x{n} modules match")

    def expect_codewords(self, path, symbol):
        actual = " ".join(self.lines("codewords", path)).split()
        want = [f"{w:02x}" for w in symbol.codewords]
        for i, w in enumerate(want):
            if i >= len(actual):
                raise TestFailed(f"Expected {len(want)} codewords, got {len(actual)}")
            if actual[i] != w:
                where = ", ".join(f"({r},{c})" for r, c in symbol.positions[8 * i:8 * i + 8])
                raise TestFailed(f"Codeword {i} (counting from 0) is wrong: expected {w}, got {actual[i]}",
                                 f"The symbol is {symbol.describe()}.\n"
                                 f"Codeword {i} is stored in these modules (row,column), most significant bit first:\n  {where}")
        if len(actual) > len(want):
            raise TestFailed(f"Expected {len(want)} codewords, got {len(actual)} (don't print the remainder bits)")
        self.log.success(f"✓ All {len(want)} codewords match")

    def expect_text(self, path, symbol, note=""):
        details = explain(symbol) + (f"\n{note}" if note else "")
        code, stdout = self.run("decode", path)
        if code != 0:
            raise TestFailed(f"Expected {symbol.text!r}, but your program failed with exit code {code}", details)
        got = stdout[:-1] if stdout.endswith(b"\n") else stdout
        got = got[:-1] if got.endswith(b"\r") else got
        if got != symbol.text.encode():
            raise TestFailed(f"Expected: {symbol.text!r}\nReceived: {got.decode('utf-8', 'backslashreplace')!r}", details)
        self.log.success(f"✓ Decoded {symbol.text!r}")


def explain(symbol):
    """What a decoder should find in a symbol, for failure messages."""
    out = [f"The symbol is {symbol.describe()}.", "Its data codewords (after error correction and deinterleaving) are:"]
    words = [f"{w:02x}" for w in symbol.data]
    out += ["  " + " ".join(words[i:i + 16]) for i in range(0, min(len(words), 64), 16)]
    if len(words) > 64:
        out.append(f"  ... ({len(words) - 64} more)")
    out.append("It looks like this:")
    m = [row + [0] for row in symbol.modules] + [[0] * (symbol.size + 1)]
    out += ["  " + "".join(" ▀▄█"[m[r][c] + 2 * m[r + 1][c]] for c in range(symbol.size)) for r in range(0, symbol.size, 2)]
    return "\n".join(out)


# ---------------------------------------------------------------- random content

WORDS = ("scan pixel module mask matrix finder timing version codeword parity bits camera label ticket menu train "
         "museum garden coffee warehouse robot signal corner square dark light decode reader").split()
ACCENTED = ["café", "naïve", "Köln", "señor", "smörgås", "€5", "日本", "🙂"]


def random_text(rng, mode, length):
    """`length` characters (bytes in byte mode) that need `mode`."""
    if mode == "numeric":
        return "".join(rng.choice("0123456789") for _ in range(length))
    if mode == "alphanumeric":
        return "".join(rng.choice(ALPHANUMERIC) for _ in range(length))
    text = rng.choice(["https://", "", "", "Hi! "])
    while len(text) < length:
        text += rng.choice(WORDS) + rng.choice([" ", " ", "-", "/", ", ", "? "])
    text = text[:length]
    if text != text.strip():
        text = text.strip() + "!" * (length - len(text.strip()))
    return text


def max_length(mode, version, level):
    length = 1
    while segments_fit([(mode, "1" * (length + 1))], version, level):
        length += 1
    return length


def random_symbol(rng, version, level=None, mask="random", mode="byte", length=None, limit=60):
    level = level or rng.choice(LEVELS)
    top = max_length(mode, version, level)
    length = min(length or rng.randint(max(1, min(top, limit) // 2), min(top, limit)), top)
    return Symbol([(mode, random_text(rng, mode, length))], version, level, rng.randrange(8) if mask == "random" else mask)


def draw(h, symbol, scale=None):
    """Writes an upright image of a symbol."""
    rng = h.rng
    scale = scale or rng.randint(3, 8 if symbol.version < 4 else 5)
    if rng.random() < 0.5:
        image = flat(rng, symbol.modules, scale)
    else:
        d, l = rng.randint(0, 50), rng.randint(180, 235)
        image = flat(rng, symbol.modules, scale, dark=(d, d + 20), light=(l, l + 20))
    return h.write(pgm(*image[:3]))


# ---------------------------------------------------------------- the image


def test_im1(h):
    rng = h.rng
    headers = ["P5\n{w} {h}\n255\n", "P5\n# made by the OpenCrafters tester\n{w} {h}\n255\n", "P5 {w} {h} 255\n",
               "P5\n{w}\n# 1 module = 4 pixels\n{h}\n# 8 bits\n255\n"]
    for header in headers:
        w, ht = rng.sample(range(20, 90), 2)
        lo, hi = rng.randint(9, 13), rng.randint(200, 255)
        pixels = [rng.randint(lo + 20, hi - 10) for _ in range(w * ht)]
        pixels[0], pixels[-1] = lo, hi  # the first pixel can look like whitespace, but it isn't
        path = h.write(pgm(w, ht, pixels, header.format(w=w, h=ht)))
        h.expect_lines("info", path, [f"size: {w}x{ht}", f"darkest: {lo}", f"brightest: {hi}"],
                       "The header is " + repr(header.format(w=w, h=ht)) + f", so the pixels start at offset {len(header.format(w=w, h=ht))}.")
    h.log.info("Checking a file that isn't a binary PGM image")
    h.expect_failure("info", h.write(rng.choice([b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR", b"GIF89a\1\0\1\0", b"BM\x36\0\0\0"]) + bytes(60)), "this isn't a PGM file")


def test_th2(h):
    rng = h.rng
    shades = [("black on white", (0, 0), (255, 255)), ("low contrast, dark", (10, 35), (90, 115)),
              ("low contrast, bright", (145, 170), (225, 250)), ("noisy", (20, 80), (170, 235))]
    for name, dark, light in shades:
        h.log.info(f"Checking an image with dark pixels from {dark[0]} to {dark[1]} and light pixels from {light[0]} to {light[1]} ({name})")
        symbol = random_symbol(rng, rng.randint(1, 3))
        scale = rng.randint(3, 7)
        w, ht, px, left, top = flat(rng, symbol.modules, scale, dark=dark, light=light)
        side = symbol.size * scale
        count = sum(map(sum, symbol.modules)) * scale * scale
        h.expect_lines("bounds", h.write(pgm(w, ht, px)), [f"dark pixels: {count}", f"symbol: {side}x{side} at {left},{top}"])


def test_gr3(h):
    for version in (1, 1, 2, h.rng.randint(3, 4), h.rng.randint(5, 6)):
        symbol = random_symbol(h.rng, version)
        h.expect_grid("modules", draw(h, symbol), symbol, symbol.modules)


# ---------------------------------------------------------------- format information


def expect_format(h, path, symbol, hint=""):
    h.expect_lines("format", path, [f"version: {symbol.version}", f"error correction: {symbol.level}", f"mask: {symbol.mask}"], hint)


def test_fm4(h):
    levels, masks = list(LEVELS) * 2, list(range(8))
    h.rng.shuffle(levels)
    h.rng.shuffle(masks)
    for level, mask in zip(levels, masks):
        symbol = random_symbol(h.rng, h.rng.randint(1, 6), level, mask)
        word = FORMAT_WORDS[LEVELS.index(level) * 8 + mask]
        expect_format(h, draw(h, symbol), symbol, f"The 15 format bits in the image are {word:015b}, "
                      f"or {word ^ 0b101010000010010:015b} after the XOR with 101010000010010.")


def test_bc5(h):
    rng = h.rng

    def near(word):  # a word with up to 3 wrong bits
        for i in rng.sample(range(15), rng.randint(1, 3)):
            word ^= 1 << i
        return word

    def lost(_):  # a word with more than 3 errors from every valid word
        while True:
            word = rng.getrandbits(15)
            if min(bin(word ^ w).count("1") for w in FORMAT_WORDS) > 3:
                return word

    def same(word):
        return word

    cases = [("up to 3 wrong bits in each copy", near, near), ("up to 3 wrong bits in each copy", near, near), ("3 wrong bits in each copy", None, None),
             ("a first copy beyond repair", lost, near), ("a second copy beyond repair", near, lost), ("an intact first copy and a destroyed second one", same, lost)]
    for name, first, second in cases:
        h.log.info(f"Checking format information with {name}")
        symbol = random_symbol(rng, rng.randint(1, 4))
        word = FORMAT_WORDS[LEVELS.index(symbol.level) * 8 + symbol.mask]
        if first is None:
            words = [word ^ sum(1 << i for i in rng.sample(range(15), 3)) for _ in range(2)]
        else:
            words = [first(word), second(word)]
        for copy, w in zip(format_positions(symbol.size), words):
            for i, (r, c) in enumerate(copy):
                symbol.modules[r][c] = w >> (14 - i) & 1
        expect_format(h, draw(h, symbol), symbol, f"The first copy (around the top left finder pattern) reads  {words[0]:015b}\n"
                      f"The second copy (bottom left and top right) reads          {words[1]:015b}\n"
                      f"The closest valid format word is                           {word:015b}")


# ---------------------------------------------------------------- from modules to text


def test_um6(h):
    masks = list(range(8))
    h.rng.shuffle(masks)
    for mask in masks:
        symbol = random_symbol(h.rng, 1, mask=mask)
        h.log.info(f"Checking a symbol with mask {mask}")
        h.expect_grid("unmask", draw(h, symbol), symbol, symbol.unmasked())


def test_cw7(h):
    for level in LEVELS:
        symbol = random_symbol(h.rng, 1, level)
        h.expect_codewords(draw(h, symbol), symbol)


def test_by8(h):
    rng = h.rng
    for level in rng.sample(LEVELS, 4):
        symbol = random_symbol(rng, 1, level)
        h.expect_text(draw(h, symbol), symbol)
    h.log.info("Checking a message that fills the symbol completely")
    level = rng.choice(LEVELS)
    symbol = random_symbol(rng, 1, level, length=max_length("byte", 1, level))
    h.expect_text(draw(h, symbol), symbol)
    h.log.info("Checking a message that isn't ASCII")
    symbol = Symbol([("byte", " ".join(rng.sample(ACCENTED, 2)))], 1, "L", rng.randrange(8))
    h.expect_text(draw(h, symbol), symbol)


def test_na9(h):
    rng = h.rng
    for mode, period in (("numeric", 3), ("alphanumeric", 2)):
        h.log.info(f"Checking {mode} mode")
        for rest in range(period):  # every possible size of the last group
            level = rng.choice("LMQ")
            length = rng.randint(2, max_length(mode, 1, level) // period - 1) * period + rest
            symbol = random_symbol(rng, 1, level, mode=mode, length=length)
            h.expect_text(draw(h, symbol), symbol)
    h.log.info("Checking leading zeros")
    text = "".join(["00" + rng.choice("123456789"), "0" + random_text(rng, "numeric", 2), "000", "0" + rng.choice(["", "7"])])
    symbol = Symbol([("numeric", text)], 1, "M", rng.randrange(8))
    h.expect_text(draw(h, symbol), symbol)


def mixed_segments(rng, version, level, count, limit=12):
    while True:
        modes, last = [], None
        for _ in range(count):
            last = rng.choice([m for m in ("numeric", "alphanumeric", "byte") if m != last])
            modes.append(last)
        segments = [(m, random_text(rng, m, rng.randint(1, limit))) for m in modes]
        if segments_fit(segments, version, level):
            return segments


def test_sg1(h):
    rng = h.rng
    for count in (2, 2, 3, 3):
        level = rng.choice("LM")
        symbol = Symbol(mixed_segments(rng, 1, level, count), 1, level, rng.randrange(8))
        h.expect_text(draw(h, symbol), symbol)
    # 41 digits take 151 of the 152 bits of a 1-L symbol, and 6 bytes and
    # 10 alphanumeric characters take all 128 bits of a 1-M symbol (60 + 68).
    h.log.info("Checking symbols with no room for a full terminator")
    symbol = random_symbol(rng, 1, "L", mode="numeric", length=41)
    h.expect_text(draw(h, symbol), symbol)
    symbol = Symbol([("byte", random_text(rng, "byte", 6)), ("alphanumeric", random_text(rng, "alphanumeric", 10))], 1, "M", rng.randrange(8))
    h.expect_text(draw(h, symbol), symbol)


SINGLE_BLOCK = [(2, "L"), (2, "M"), (2, "Q"), (2, "H"), (3, "L"), (3, "M"), (4, "L"), (5, "L")]


def test_al2(h):
    rng = h.rng
    h.log.info("Checking the raw codewords of versions 2 to 6")
    for version in range(2, 7):
        symbol = random_symbol(rng, version)
        h.expect_codewords(draw(h, symbol), symbol)
    h.log.info("Checking the text of symbols with a single block")
    for version, level in rng.sample(SINGLE_BLOCK[:4], 2) + rng.sample(SINGLE_BLOCK[4:], 2):
        symbol = random_symbol(rng, version, level, mode=rng.choice(["byte", "byte", "alphanumeric"]), limit=100)
        h.expect_text(draw(h, symbol), symbol)


UNEVEN = [(5, "Q"), (5, "H"), (7, "Q"), (7, "H"), (8, "M"), (8, "Q"), (8, "H"), (9, "M"), (9, "Q"), (9, "H")]


def test_vi7(h):
    for version in h.rng.sample(range(7, 11), 4):
        h.log.info(f"Checking the raw codewords of a version {version} symbol")
        symbol = random_symbol(h.rng, version)
        h.expect_codewords(draw(h, symbol, 4), symbol)


def test_bl3(h):
    rng = h.rng
    h.log.info("Checking symbols with blocks of the same size")
    for version, level in rng.sample([(3, "Q"), (3, "H"), (4, "M"), (4, "Q"), (4, "H"), (6, "L"), (6, "M"), (7, "L"), (8, "L"), (9, "L")], 2):
        symbol = random_symbol(rng, version, level, limit=120)
        h.expect_text(draw(h, symbol), symbol)
    h.log.info("Checking symbols with blocks of different sizes")
    for version, level in rng.sample(UNEVEN, 3):
        symbol = random_symbol(rng, version, level, limit=120)
        h.expect_text(draw(h, symbol), symbol)
    h.log.info("Checking version 10, with longer character counts")
    level = rng.choice(LEVELS)
    symbol = Symbol(mixed_segments(rng, 10, level, 3, 25), 10, level, rng.randrange(8))
    h.expect_text(draw(h, symbol), symbol)


# ---------------------------------------------------------------- error correction


def capacity(symbol):
    """Errors per block the tester allows itself. The standard reserves a few
    codewords of the smallest symbols for detecting misreads."""
    reserved = {(1, "L"): 3, (1, "M"): 2, (1, "Q"): 1, (1, "H"): 1, (2, "L"): 2, (3, "L"): 1}.get((symbol.version, symbol.level), 0)
    return (symbol.ec_len - reserved) // 2


def corrupt(rng, symbol, counts):
    """Damages counts[b] random codewords of each block b. Returns their positions."""
    where = [sorted(rng.sample(range(len(block)), n)) for block, n in zip(symbol.blocks, counts)]
    index = {key: i for i, key in enumerate(symbol.order)}
    for b, positions in enumerate(where):
        for i in positions:
            symbol.damage_codeword(index[b, i], rng.randint(1, 255))
    return where


def small_or_blocky(rng, blocks):
    """A symbol with one block, or with several."""
    return random_symbol(rng, *rng.choice([(1, "M"), (1, "Q"), (1, "H"), (2, "M"), (2, "H"), (3, "M")] if blocks == 1 else
                                           [(3, "Q"), (3, "H"), (4, "M"), (4, "Q"), (4, "H"), (5, "Q"), (5, "H"), (7, "Q")]))


def test_sy1(h):
    rng = h.rng
    for name, blocks, damage in (("intact", 1, False), ("damaged", 1, True), ("damaged", 1, True), ("damaged", 2, True), ("damaged", 2, True)):
        symbol = small_or_blocky(rng, blocks)
        h.log.info(f"Checking {'an' if name == 'intact' else 'a'} {name} {symbol.version}-{symbol.level} symbol")
        counts = [rng.randint(0, capacity(symbol)) if damage else 0 for _ in symbol.blocks]
        if damage:
            counts[rng.randrange(len(counts))] = rng.randint(1, capacity(symbol))
        corrupt(rng, symbol, counts)
        path = draw(h, symbol)
        first = " ".join(f"{w:02x}" for w in symbol.blocks[0])
        h.expect_lines("syndromes", path, [f"block {i + 1}: " + " ".join(f"{s:02x}" for s in syndromes(b, symbol.ec_len)) for i, b in enumerate(symbol.blocks)],
                       f"Block 1 is {len(symbol.blocks[0])} codewords long, {symbol.ec_len} of them for error correction:\n  {first}")


def test_lo2(h):
    rng = h.rng
    for name, blocks in (("one error", 1), ("two errors", 1), ("as many errors as possible", 1), ("errors in some blocks", 2), ("as many errors as possible", 2)):
        symbol = small_or_blocky(rng, blocks)
        h.log.info(f"Checking a {symbol.version}-{symbol.level} symbol with {name}")
        top = capacity(symbol)
        counts = {"one error": [1], "two errors": [2], "errors in some blocks": [rng.randint(0, min(3, top)) for _ in symbol.blocks]}.get(name, [top] * len(symbol.blocks))
        if name == "errors in some blocks":
            counts[0], counts[-1] = 0, rng.randint(1, 3)
        where = corrupt(rng, symbol, counts)
        syn = " ".join(f"{s:02x}" for s in syndromes(symbol.blocks[-1], symbol.ec_len))
        h.expect_lines("errors", draw(h, symbol), [f"block {i + 1}: " + (" ".join(map(str, w)) or "none") for i, w in enumerate(where)],
                       f"The syndromes of block {len(where)}, which has {len(symbol.blocks[-1])} codewords, are:\n  {syn}")


def stain(rng, symbol):
    """Covers part of the symbol with a stain, as large as error correction allows."""
    n, value = symbol.size, rng.randint(0, 1)
    cy, cx = rng.uniform(9, n - 3), rng.uniform(9, n - 3)
    ratio = rng.uniform(0.6, 1.6)
    index = {pos: i // 8 for i, pos in enumerate(symbol.positions)}
    best, radius = [], 1.0
    while radius < n / 2:
        cells = [(r, c) for r in range(n) for c in range(n) if ((r - cy) * ratio) ** 2 + ((c - cx) / ratio) ** 2 <= radius ** 2]
        touched = {index[cell] for cell in cells if cell in index}
        per_block = [0] * len(symbol.blocks)
        for i in touched:
            if i < len(symbol.order):
                per_block[symbol.order[i][0]] += 1
        if max(per_block) > capacity(symbol):
            break
        best, radius = cells, radius + 0.25
    symbol.paint(best, value)


def test_fx3(h):
    rng = h.rng
    h.log.info("Checking symbols with random errors")
    for blocks in (1, 1, 2, 2):
        symbol = small_or_blocky(rng, blocks)
        corrupt(rng, symbol, [capacity(symbol)] * len(symbol.blocks))
        h.expect_text(draw(h, symbol), symbol, f"{capacity(symbol)} codewords of every block are damaged (blocks have {symbol.ec_len} error correction codewords).")
    h.log.info("Checking stained symbols")
    for version, level in ((rng.randint(2, 4), "H"), (rng.randint(5, 7), "Q"), (rng.randint(8, 10), "H")):
        symbol = random_symbol(rng, version, level)
        stain(rng, symbol)
        h.expect_text(draw(h, symbol), symbol, "Part of the symbol is covered by a stain.")
    h.log.info("Checking a symbol that's damaged beyond repair")
    symbol = random_symbol(rng, *rng.choice([(4, "Q"), (5, "M"), (7, "H"), (8, "Q")]))
    corrupt(rng, symbol, [len(block) for block in symbol.blocks])
    h.expect_failure("decode", draw(h, symbol), "too many codewords are damaged")


# ---------------------------------------------------------------- photos


def photo(h, version, **options):
    level = h.rng.choice(options.pop("levels", LEVELS))
    symbol = random_symbol(h.rng, version, level, mask=None, limit=40)
    return symbol, Photo(h.rng, symbol.modules, **options)


def test_fp1(h):
    rng = h.rng
    for angle in (0, rng.uniform(8, 37), rng.uniform(95, 170), rng.uniform(190, 350)):
        symbol, image = photo(h, rng.randint(1, 5), angle=angle)
        h.log.info(f"Checking a symbol rotated by {angle:.0f} degrees")
        want = [f"{name}: {x:.0f},{y:.0f}" for name, (x, y) in zip(("top left", "top right", "bottom left"), image.finders)]
        actual = h.lines("finders", h.write(image.pgm()))
        details = "The finder patterns are centered at:\n  " + "\n  ".join(want)
        if len(actual) != 3:
            raise TestFailed(f"Expected 3 lines, got {len(actual)}", details)
        for line, expected, (x, y) in zip(actual, want, image.finders):
            m = re.fullmatch(re.escape(expected.split(":")[0]) + r": (-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)", line)
            if not m:
                raise TestFailed(f"Expected a line like {expected!r}, got {line!r}", details)
            off = math.dist((x, y), (float(m[1]), float(m[2])))
            if off > image.module_px:
                raise TestFailed(f"Expected {expected!r}, got {line!r}: that's {off:.1f} pixels off, and a module is {image.module_px:.1f} pixels wide", details)
        h.log.success("✓ Found the three finder patterns")


def expect_photo(h, symbol, image, note):
    h.log.info(f"Checking a version {symbol.version} symbol {note}")
    tl, tr, bl = (f"{x:.0f},{y:.0f}" for x, y in image.finders)
    where = f"Its finder patterns are centered at {tl} (top left), {tr} (top right) and {bl} (bottom left)."
    if symbol.version > 1:
        x, y = project(image.forward, symbol.size - 6.5, symbol.size - 6.5)
        where += f"\nIts bottom right alignment pattern is centered at {x:.0f},{y:.0f}."
    h.expect_text(h.write(image.pgm()), symbol, where)


def test_rt2(h):
    rng = h.rng
    for version, angle in ((1, rng.uniform(5, 40)), (rng.randint(2, 3), rng.uniform(50, 180)), (rng.randint(4, 5), rng.uniform(180, 270)), (6, rng.uniform(270, 355))):
        symbol, image = photo(h, version, angle=angle)
        expect_photo(h, symbol, image, f"rotated by {angle:.0f} degrees")


def test_pv3(h):
    for versions in ((2, 3), (4, 5), (5, 6), (6, 6)):
        symbol, image = photo(h, h.rng.randint(*versions), tilt=0.07, levels="MQH")
        expect_photo(h, symbol, image, f"rotated by {image.angle:.0f} degrees and seen at an angle")


# Pixel value of ink in the bright part of the photo, where paper is 235. At most
# 32% of the light reaches the shade, so paper is 75 or less there: darker than
# the ink on the bright side. No single threshold can decode the image.
INK = 100


def test_lt4(h):
    rng = h.rng
    for versions, noise, blur, tilt in (((1, 2), 0, False, 0), ((2, 3), 4, False, 0), ((3, 5), 4, True, 0.04), ((4, 6), 5, True, 0.05)):
        symbol, image = photo(h, rng.randint(*versions), shade=rng.uniform(0.25, 0.32), noise=noise, blur=blur, tilt=tilt, levels="MQH", light=235, dark=INK)
        extras = [f"rotated by {image.angle:.0f} degrees", "with uneven light"] + ["noise"] * bool(noise) + ["blur"] * blur + ["perspective"] * bool(tilt)
        expect_photo(h, symbol, image, ", ".join(extras))


STAGES = {
    "im1": test_im1, "th2": test_th2, "gr3": test_gr3, "fm4": test_fm4, "bc5": test_bc5, "um6": test_um6,
    "cw7": test_cw7, "by8": test_by8, "na9": test_na9, "sg1": test_sg1, "al2": test_al2, "vi7": test_vi7, "bl3": test_bl3,
    "sy1": test_sy1, "lo2": test_lo2, "fx3": test_fx3,
    "fp1": test_fp1, "rt2": test_rt2, "pv3": test_pv3, "lt4": test_lt4,
}


def main():
    repo_dir = os.environ.get("CODECRAFTERS_REPOSITORY_DIR")
    cases = json.loads(os.environ.get("CODECRAFTERS_TEST_CASES_JSON", "[]"))
    if not repo_dir or not cases:
        print("CODECRAFTERS_REPOSITORY_DIR and CODECRAFTERS_TEST_CASES_JSON must be set", file=sys.stderr)
        return 1
    seed = os.environ.get("OPENCRAFTERS_SEED")
    rng = random.Random(int(seed) if seed else None)

    for i, case in enumerate(cases):
        if i:
            print(flush=True)
        log = Logger(case["tester_log_prefix"])
        log.info(f"Running tests for {case['title']}")
        test = STAGES.get(case["slug"])
        if test is None:
            log.error(f'This tester doesn\'t know about stage "{case["slug"]}"')
            log.error("Test failed")
            return 1
        harness = Harness(log, repo_dir, case["slug"], rng)
        try:
            test(harness)
        except TestFailed as e:
            log.error(str(e))
            if e.details:
                log.plain(e.details)
            log.error(f"The test images are in {harness.workdir}")
            log.error("Test failed")
            return 1
        log.success("Test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
