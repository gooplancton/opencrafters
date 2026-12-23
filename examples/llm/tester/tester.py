#!/usr/bin/env python3
"""Tester for "Build your own LLM".

Implements the CodeCrafters tester protocol: reads CODECRAFTERS_REPOSITORY_DIR
and CODECRAFTERS_TEST_CASES_JSON, runs the listed stages in order, stops at the
first failure and exits non-zero if any stage failed.

Every run makes new small models with random weights, in the same format as the
real one, and compares the player's numbers with the reference in model.py.
They're written to $TMPDIR/opencrafters-llm/<stage>/. Set OPENCRAFTERS_SEED to
get the same models every time.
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
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import model as nano  # noqa: E402
from model import Cache, Config, Model, Tokenizer, norm, softmax  # noqa: E402

YELLOW, BLUE, GREEN, RED, RESET = "\033[33m", "\033[94m", "\033[92m", "\033[91m", "\033[0m"
TIMEOUT = 20
MAX_LOGGED_LINES = 30
MAX_LINE = 160
TOLERANCE = 2e-3
REAL_MODEL = os.path.join(os.environ.get("OPENCRAFTERS_MODELS") or os.path.expanduser("~/.cache/opencrafters/models"), "nanochat-d20")


class TestFailed(Exception):
    def __init__(self, message, details=""):
        super().__init__(message)
        self.details = details  # printed without the error color


class TimedOut(TestFailed):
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


def short(text, size=MAX_LINE):
    return text if len(text) <= size else text[:size] + f"... ({len(text) - size} more characters)"


def quote(arg):
    arg = str(arg)
    return arg if arg and all(c.isalnum() or c in "/._-,:=~" for c in arg) else "'" + arg.replace("'", "'\\''").replace("\n", "\\n") + "'"


def show(data):
    return repr(data.decode("utf-8", "backslashreplace"))


class Result:
    """cpu is the processor time of all threads. Unlike seconds, it hardly depends on what else the computer is doing."""

    def __init__(self, code, stdout, seconds=0.0, cpu=0.0, peak=0):
        self.code, self.stdout, self.seconds, self.cpu, self.peak = code, stdout, seconds, cpu, peak


class Harness:
    def __init__(self, log, repo_dir, stage_slug, rng):
        self.log, self.repo_dir, self.rng = log, repo_dir, rng
        self.np = np.random.default_rng(rng.getrandbits(32))
        self.workdir = os.path.join(tempfile.gettempdir(), "opencrafters-llm", stage_slug)
        shutil.rmtree(self.workdir, ignore_errors=True)
        os.makedirs(self.workdir)
        self.count = 0

    # -------------------------------------------------------- making small models

    def path(self, name):
        self.count += 1
        return os.path.join(self.workdir, f"{self.count:02}-{name}")

    def tokenizer(self, size=512):
        return Tokenizer.load(os.path.join(HERE, "tokens.txt"), size)

    def weights(self, config, normal=0, scale=1.0):
        """Random weights. Tokens from `normal` on (the special ones) are unlikely to be generated."""
        g, d, k = self.np.normal, config.dim, config.kv_heads * config.head_dim
        w = {"lm_head.weight": g(0, 3 * scale / math.sqrt(d), (config.vocab, d)), "model.embed_tokens.weight": g(0, 1, (config.vocab, d))}
        if normal:
            w["lm_head.weight"][normal:] *= 0.05
        for i in range(config.layers):
            p = f"model.layers.{i}."
            w[p + "mlp.fc1.weight"] = g(0, 1 / math.sqrt(d), (4 * d, d))
            w[p + "mlp.fc2.weight"] = g(0, 0.6 / math.sqrt(4 * d), (d, 4 * d))
            w[p + "self_attn.k_proj.weight"] = g(0, 1 / math.sqrt(d), (k, d))
            w[p + "self_attn.o_proj.weight"] = g(0, 1.5 / math.sqrt(d), (d, d))
            w[p + "self_attn.q_proj.weight"] = g(0, 1 / math.sqrt(d), (d, d))
            w[p + "self_attn.v_proj.weight"] = g(0, 1.2 / math.sqrt(d), (k, d))
        return {n: nano.round_bf16(a.astype(np.float32)) for n, a in w.items()}

    def save(self, config, weights, tokenizer=None, name="model", dtype=None):
        directory = self.path(name)
        os.makedirs(directory)
        with open(os.path.join(directory, "config.json"), "w") as f:
            json.dump(config.to_json(), f, indent=2)
        kind = dtype or self.rng.choice(["BF16", "F32"])
        encode = {"BF16": nano.f32_to_bf16, "F32": lambda a: a.astype("<f4").tobytes()}[kind]
        nano.write_safetensors(os.path.join(directory, "model.safetensors"),
                               {n: (kind, a.shape, encode(a)) for n, a in weights.items()}, self.rng)
        if tokenizer:
            tokenizer.save(directory)
        return directory

    def config(self, vocab=521, layers=None, **options):
        dim, heads, kv = self.rng.choice([(64, 4, 2), (48, 4, 4), (64, 8, 2), (72, 6, 3), (40, 5, 1)])
        return Config(dim, layers or self.rng.choice([1, 2, 3]), heads, kv, vocab, **options)

    def small(self, layers=None, name="model", config=None, scale=1.0):
        """Returns (directory, reference model, tokenizer)."""
        tokenizer = self.tokenizer()
        config = config or self.config(tokenizer.vocab, layers)
        weights = self.weights(config, len(tokenizer.tokens), scale)
        return self.save(config, weights, tokenizer, name), Model(config, weights), tokenizer

    def scripted(self, tokenizer, tokens):
        """A model without attention that says `tokens` (all different) after <|assistant_start|>, then stops."""
        dim = -(-tokenizer.vocab // 8) * 8
        config = Config(dim, 2, 4, 2, tokenizer.vocab)
        weights = {n: np.zeros_like(a) for n, a in self.weights(config).items()}
        weights["model.embed_tokens.weight"][np.arange(tokenizer.vocab), np.arange(tokenizer.vocab)] = 1
        chain = [tokenizer.special["<|assistant_start|>"], *tokens, tokenizer.special["<|assistant_end|>"]]
        assert len(set(chain)) == len(chain), chain
        for a, b in zip(chain, chain[1:]):
            weights["lm_head.weight"][b, a] = 1
        return self.save(config, weights, tokenizer, "scripted"), config, weights

    def ids(self, low, high, vocab=521):
        return [self.rng.randrange(vocab) for _ in range(self.rng.randint(low, high))]

    # ------------------------------------------------------ running the program

    def run(self, *args, stdin=None, timeout=TIMEOUT, quiet=False, env=None):
        args = [str(a) for a in args]
        self.log.plain(short("$ " + (f"printf {quote(stdin)} | " if stdin is not None else "") + "./your_program.sh " + " ".join(map(quote, args)), 400))
        out, err = tempfile.TemporaryFile(), tempfile.TemporaryFile()
        source = tempfile.TemporaryFile()
        source.write((stdin or "").encode())
        source.seek(0)
        started = time.monotonic()
        proc = subprocess.Popen(["./your_program.sh", *args], cwd=self.repo_dir, stdin=source, stdout=out, stderr=err,
                                env={**os.environ, **(env or {})}, start_new_session=True)
        try:
            while True:
                pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if pid:
                    break
                if time.monotonic() - started > timeout:
                    os.killpg(proc.pid, 9)
                    os.wait4(proc.pid, 0)
                    proc.returncode = -9
                    raise TimedOut(f"Your program didn't finish within {timeout} seconds")
                time.sleep(0.002)
        finally:
            seconds = time.monotonic() - started
            out.seek(0)
            err.seek(0)
            stdout, stderr = out.read(), err.read()
            self.show_output(stdout if not quiet else b"", stderr)
        proc.returncode = code = os.waitstatus_to_exitcode(status)
        if code != 0:
            raise TestFailed(f"Expected exit code 0, got {code}")
        return Result(code, stdout, seconds, usage.ru_utime + usage.ru_stime, usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024))

    def show_output(self, *streams):
        lines = [line for s in streams for line in s.decode("utf-8", "backslashreplace").splitlines()]
        for line in lines[:MAX_LOGGED_LINES]:
            print(f"{YELLOW}[your_program]{RESET} {short(line)}", flush=True)
        if len(lines) > MAX_LOGGED_LINES:
            print(f"{YELLOW}[your_program]{RESET} ... ({len(lines) - MAX_LOGGED_LINES} more lines)", flush=True)

    # ----------------------------------------------------------- expectations

    def expect_lines(self, result, expected, hint=""):
        actual = [line.rstrip() for line in result.stdout.decode("utf-8", "replace").split("\n")]
        while actual and not actual[-1]:
            actual.pop()
        for i, want in enumerate(expected):
            if i >= len(actual):
                raise TestFailed(f"Expected {len(expected)} lines, got {len(actual)}. Missing line {i + 1}:\n  {want}", hint)
            if actual[i] != want:
                raise TestFailed(f"Line {i + 1} is wrong.\nExpected: {want!r}\nReceived: {short(actual[i])!r}", hint)
        if len(actual) > len(expected):
            raise TestFailed(f"Expected {len(expected)} lines, got {len(actual)}. Unexpected line {len(expected) + 1}:\n  {short(actual[len(expected)])}", hint)
        self.log.success("✓ " + (short("; ".join(expected)) if len(expected) <= 2 else f"All {len(expected)} lines match"))

    def expect_ids(self, result, expected, explain=None):
        text = result.stdout.decode("utf-8", "replace").split()
        try:
            actual = [int(t) for t in text]
        except ValueError:
            raise TestFailed(f"Expected token ids separated by spaces, got {short(' '.join(text))!r}")
        if actual != expected:
            raise TestFailed(f"Expected: {' '.join(map(str, expected))}\nReceived: {' '.join(map(str, actual))}", explain() if explain else "")
        self.log.success(f"✓ {len(expected)} token ids match")

    def matrix(self, result, rows, cols):
        out = []
        for line in result.stdout.decode("utf-8", "replace").splitlines():
            if line.strip():
                try:
                    out.append([float(v) for v in line.split()])
                except ValueError:
                    raise TestFailed(f"Expected only numbers separated by spaces, got the line {short(line)!r}")
        if len(out) != rows:
            raise TestFailed(f"Expected {rows} line{'s' * (rows != 1)} of {cols} numbers, got {len(out)} lines")
        for i, row in enumerate(out):
            if len(row) != cols:
                raise TestFailed(f"Expected {cols} numbers on line {i + 1}, got {len(row)}")
        return np.array(out)

    def expect_matrix(self, result, expected, mistakes=(), names=("line", "number"), tolerance=TOLERANCE):
        """mistakes: (what went wrong, the numbers you'd get then), for a helpful message."""
        expected = np.atleast_2d(expected)
        compare(self, self.matrix(result, *expected.shape), expected, mistakes, names, tolerance)

    def expect_text(self, result, expected, note=""):
        got = result.stdout[:-1] if result.stdout.endswith(b"\n") else result.stdout
        if got != expected:
            same = 0
            while same < min(len(got), len(expected)) and got[same] == expected[same]:
                same += 1
            raise TestFailed(f"Expected: {show(expected)}\nReceived: {show(got)}", (f"The first {same} bytes match.\n" if same else "") + note)
        self.log.success(f"✓ {short(show(expected))}")


def compare(h, actual, expected, mistakes=(), names=("line", "number"), tolerance=TOLERANCE):
    bad = ~(np.abs(actual - expected) <= tolerance)  # also catches NaN
    if bad.any():
        r, c = np.argwhere(bad)[0]
        hint = ""
        for text, wrong in mistakes:
            wrong = np.atleast_2d(wrong)
            if wrong.shape == actual.shape and (np.abs(wrong - actual) <= tolerance).all():
                hint = f"These are the numbers you get {text}."
        raise TestFailed(f"{int(bad.sum())} of {expected.size} numbers are wrong. The first one is {names[1]} {c} of {names[0]} {r} (counting from 0):\n"
                         f"Expected: {expected[r, c]:.4f}\nReceived: {actual[r, c]:.4f}", hint)
    h.log.success(f"✓ All {expected.size} numbers match")


# -------------------------------------------------------------- the weights file

def test_tn1(h):
    for i in range(3):
        config = h.config(vocab=h.rng.choice([100, 300]))
        weights = h.weights(config)
        kind = ["BF16", "F32", "BF16"][i]
        directory = h.save(config, weights, dtype=kind)
        h.expect_lines(h.run("tensors", directory), [f"{n} {kind} {'x'.join(map(str, weights[n].shape))}" for n in sorted(weights)])


def test_wt2(h):
    for kind in ("F32", "BF16"):
        config = h.config(vocab=120)
        weights = h.weights(config)
        directory = h.save(config, weights, dtype=kind)
        for name in h.rng.sample(sorted(weights), 3):
            row = h.rng.randrange(len(weights[name]))
            h.expect_matrix(h.run("row", directory, name, row), weights[name][row], [
                ("for a row of the transposed matrix", weights[name].reshape(weights[name].shape[::-1], order="C").T.reshape(-1)[:weights[name].shape[1]])], tolerance=1e-4)


# ----------------------------------------------------------------- the tokenizer

SENTENCES = [
    "The quick brown fox jumps over the lazy dog.", "Hello, world!", "It's 2026, and they've trained 1234567 models...",
    "def add(a, b):\n    return a + b\n", "Prices rose 12.5% (again) in 1998!!\n\nWhy?", "  two spaces   three", "naïve café, Zürich", "東京は日本の首都です",
    "nice 🙂🙂 work", "I'll say \"we'd better\"; you're RIGHT, DON'T", "tabs\t\tand\r\nWindows lines \r\n\r\n end ", "x=y**2 # square", "   ", "a", "'s 'LL 'x ''",
    "http://example.com/a_b-c?d=1&e=22", "€5 or £10 – cheap",
]


def random_text(h):
    parts = "the and model token attention layer learn's we'll 7 42 1999 3.14 , . ! ?? -- ( ) \n \n\n ' \" é ß 語 🙂 \t # == ++ of in".split(" ")
    return "".join(h.rng.choice(parts) + h.rng.choice([" ", " ", "", "  "]) for _ in range(h.rng.randint(6, 16)))


def test_dc3(h):
    tokenizer = h.tokenizer(4096)
    directory = h.path("model")
    os.makedirs(directory)
    tokenizer.save(directory)
    cases = [tokenizer.encode(t) for t in ("Hello, world!", "naïve café", "東京 🙂")]
    cases.append([tokenizer.special["<|bos|>"], tokenizer.special["<|user_start|>"], *tokenizer.encode("Hi there"), tokenizer.special["<|user_end|>"]])
    cases += [tokenizer.encode(random_text(h)) for _ in range(3)]
    for ids in cases:
        h.expect_text(h.run("decode", directory, *ids), tokenizer.decode_bytes(ids))


def explain_merges(tokenizer, chunk):
    def explain():
        out, parts = [f"The merges for {show(chunk)}, with the id of each new token:"], [bytes([b]) for b in chunk]
        while len(parts) > 1:
            ranks = [tokenizer.ids.get(a + b, math.inf) for a, b in zip(parts, parts[1:])]
            if min(ranks) == math.inf:
                break
            i = ranks.index(min(ranks))
            out.append(f"  {show(parts[i])} + {show(parts[i + 1])} = {ranks[i]}")
            parts[i:i + 2] = [parts[i] + parts[i + 1]]
        return "\n".join(out)
    return explain


def test_mg4(h):
    tokenizer = h.tokenizer(4096)
    directory = h.path("model")
    os.makedirs(directory)
    tokenizer.save(directory)
    words = ["the", " attention", " transformers", "é", "aaaaaaa", "x"] + h.rng.sample(
        [" probability", " understanding", " environmental", "international", " mississippi", " banana", " embedding", " qqqzz", " internationalization", "ssssss", " café", "日本"], 5)
    for word in words:
        h.expect_ids(h.run("merge", directory, word), tokenizer.merge(word.encode()), explain_merges(tokenizer, word.encode()))


def test_sp5(h):
    tokenizer = h.tokenizer(4096)
    directory = h.path("model")
    os.makedirs(directory)
    tokenizer.save(directory)
    for text in SENTENCES + [random_text(h) for _ in range(6)]:
        chunks = "The text splits into these chunks: " + " ".join(f"[{c}]" for c in nano.split(text)).replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
        h.expect_ids(h.run("encode", directory, text), tokenizer.encode(text), lambda: chunks)


def train_tokenizer(text, size):
    counts = {}
    for chunk in nano.split(text):
        counts[chunk] = counts.get(chunk, 0) + 1
    words = [(list(c.encode()), n) for c, n in counts.items()]
    merges = []
    while 256 + len(merges) < size:
        pairs = {}
        for ids, n in words:
            for p in zip(ids, ids[1:]):
                pairs[p] = pairs.get(p, 0) + n
        if not pairs:
            break
        best = min(pairs, key=lambda p: (-pairs[p], p))
        new = 256 + len(merges)
        merges.append((*best, pairs[best]))
        for ids, _ in words:
            i = 0
            while i < len(ids) - 1:
                if (ids[i], ids[i + 1]) == best:
                    ids[i:i + 2] = [new]
                i += 1
    return merges


def test_tr6(h):
    words = "low lower lowest new newer newest wide wider widest slow slowly snow show the then there other mother".split()
    texts = ["aaab aaab aaaa aa", "low low low lower lower newest newest newest widest"]
    texts.append(" ".join(h.rng.choices(words, k=60)) + ".\n")
    texts.append("".join(h.rng.choice(words) + h.rng.choice([" ", " ", ", ", ". ", "\n", " 42 ", " é "]) for _ in range(400)))
    for text, size in zip(texts, (262, 270, 290, 340)):
        path = h.path("text.txt")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        merges = train_tokenizer(text, size)
        got = h.run("train-tokenizer", path, size)
        note = "How often each pair occurred when it was merged:\n" + "\n".join(f"  {256 + i} {a} {b}: {n} times" for i, (a, b, n) in enumerate(merges[:12]))
        h.expect_lines(got, [f"{256 + i} {a} {b}" for i, (a, b, _) in enumerate(merges)], note)


# --------------------------------------------------------------------- the model

def test_em7(h):
    for _ in range(3):
        directory, m, _ = h.small()
        ids = h.ids(1, 6)
        raw = m.embed[ids]
        h.expect_matrix(h.run("embed", directory, *ids, quiet=True), m.embedded(ids), [
            ("without the normalization", raw),
            ("if you divide by the sum of squares, without the square root", raw / np.mean(raw * raw, axis=1, keepdims=True)),
            ("if you subtract the mean first (that's layer norm)", (raw - raw.mean(1, keepdims=True)) / raw.std(1, keepdims=True)),
            ("if you divide by the length (the sum instead of the mean)", raw / np.linalg.norm(raw, axis=1, keepdims=True))], ("token", "number"))


def test_qh8(h):
    for i in range(4):
        directory, m, _ = h.small()
        c = m.config
        ids = h.ids(1, 1) if i == 0 else h.ids(2, 7)
        x, w = norm(m.embedded(ids)), m.layers[0]["self_attn.q_proj"]
        q = (x @ w.T).reshape(len(ids), c.heads, c.head_dim)
        rows = lambda a: norm(a).reshape(len(ids), -1)  # noqa: E731
        h.log.plain(f"This model has {c.heads} heads with {c.head_dim} numbers each")
        h.expect_matrix(h.run("query-heads", directory, *ids, quiet=True), rows(q), [
            ("without the normalization at the end", q.reshape(len(ids), -1)),
            ("if you normalize the whole row instead of each head on its own", norm(q.reshape(len(ids), -1))),
            ("with the rotation. That belongs to the `queries` command only", rows(m.rotate(q))),
            ("if you multiply with the columns of the matrix instead of its rows", rows((x @ w).reshape(q.shape))),
            ("if you print the heads in a different order (all tokens of head 0 first)", rows(q).reshape(len(ids), c.heads, -1).transpose(1, 0, 2).reshape(len(ids), -1))],
            ("token", "number"))


def test_rp8(h):
    for i in range(4):
        directory, m, _ = h.small()
        c = m.config
        ids = [h.rng.randrange(521)] if i == 0 else [h.rng.randrange(521)] * 3 if i == 1 else h.ids(3, 9)
        x = norm(m.embedded(ids))
        q = (x @ m.layers[0]["self_attn.q_proj"].T).reshape(len(ids), c.heads, c.head_dim)
        rows = lambda a: norm(a).reshape(len(ids), -1)  # noqa: E731
        half = c.head_dim // 2
        angle = np.outer(np.arange(len(ids)), c.theta ** (-np.arange(half) / half))[:, None, :]
        pairs = q.copy()
        pairs[..., 0::2] = q[..., 0::2] * np.cos(angle) + q[..., 1::2] * np.sin(angle)
        pairs[..., 1::2] = q[..., 1::2] * np.cos(angle) - q[..., 0::2] * np.sin(angle)
        back = np.concatenate([q[..., :half] * np.cos(angle) - q[..., half:] * np.sin(angle), q[..., half:] * np.cos(angle) + q[..., :half] * np.sin(angle)], axis=2)
        h.expect_matrix(h.run("queries", directory, *ids, quiet=True), rows(m.rotate(q)), [
            ("without the rotation", rows(q)), ("without the normalization at the end", m.rotate(q).reshape(len(ids), -1)),
            ("if you normalize the whole row instead of each head on its own", norm(m.rotate(q).reshape(len(ids), -1))),
            ("if you pair neighbors (0 with 1, 2 with 3) instead of the two halves", rows(pairs)),
            ("if you rotate in the opposite direction", rows(back)),
            ("if you count positions from 1", rows(m.rotate(q, 1)))], ("token", "number"))


def scores_of(m, ids, layer=0):
    c = m.config
    x = norm(m.embedded(ids))
    q = m.queries(x, layer)
    k = norm(m.rotate((x @ m.layers[layer]["self_attn.k_proj"].T).reshape(len(x), c.kv_heads, c.head_dim)))
    k = np.repeat(k, c.heads // c.kv_heads, axis=1)
    return np.einsum("qhd,khd->hqk", q, k)


def test_at9(h):
    for i in range(4):
        directory, m, _ = h.small()
        c = m.config
        ids, head = h.ids(4, 7) if i else h.ids(1, 1), h.rng.randrange(c.heads)
        s = scores_of(m, ids)[head]
        mask = np.where(np.arange(len(ids))[None, :] > np.arange(len(ids))[:, None], -np.inf, 0)
        d = math.sqrt(c.head_dim)
        h.expect_matrix(h.run("attention-weights", directory, head, *ids), softmax(s / d + mask), [
            ("without the causal mask", softmax(s / d)), ("without dividing by the square root of the head size", softmax(s + mask)),
            ("if you set the masked scores to 0 before the softmax", softmax(np.where(mask < 0, 0, s / d))),
            ("if you zero the masked weights after the softmax", np.where(mask < 0, 0, softmax(s / d))),
            ("if you mask the past instead of the future", softmax(s / d + np.where(mask.T < 0, -np.inf, 0)))], ("token", "weight"))


def test_mh1(h):
    for _ in range(4):
        directory, m, _ = h.small()
        c, ids = m.config, h.ids(3, 8)
        x = norm(m.embedded(ids))
        out, weights = m.attention(x, 0)
        v = (x @ m.layers[0]["self_attn.v_proj"].T).reshape(len(ids), c.kv_heads, c.head_dim)
        v = np.repeat(v, c.heads // c.kv_heads, axis=1)
        plain = np.einsum("hqk,khd->qhd", weights, v).reshape(len(ids), c.dim)
        rotated = np.einsum("hqk,khd->qhd", weights, m.rotate(v)).reshape(len(ids), c.dim) @ m.layers[0]["self_attn.o_proj"].T
        h.log.plain(f"This model has {c.heads} query heads and {c.kv_heads} key/value head{'s' * (c.kv_heads != 1)}")
        h.expect_matrix(h.run("attention", directory, *ids, quiet=True), out, [
            ("without the output projection (o_proj)", plain), ("if you rotate the values too", rotated)], ("token", "number"))


def test_ml2(h):
    for _ in range(3):
        directory, m, _ = h.small()
        ids = h.ids(1, 6)
        x, w = norm(m.embedded(ids)), m.layers[0]
        y = x @ w["mlp.fc1"].T
        h.expect_matrix(h.run("mlp", directory, *ids, quiet=True), m.mlp(x, 0), [
            ("with a plain ReLU, without squaring", np.maximum(y, 0) @ w["mlp.fc2"].T),
            ("if you square before the ReLU", np.square(y) @ w["mlp.fc2"].T), ("without an activation function", y @ w["mlp.fc2"].T)], ("token", "number"))


def test_bk3(h):
    for layers in (1, 2, 4):
        directory, m, _ = h.small(layers)
        ids = h.ids(3, 12)
        wrong = {}
        for kind in ("final", "residual", "parallel", "prenorm"):
            x = m.embedded(ids)
            for i in range(layers):
                if kind == "parallel":
                    x = x + m.attention(norm(x), i)[0] + m.mlp(norm(x), i)
                elif kind == "residual":
                    x = m.mlp(norm(m.attention(norm(x), i)[0]), i)
                elif kind == "prenorm":
                    x = x + m.attention(x, i)[0]
                    x = x + m.mlp(x, i)
                else:
                    x = x + m.attention(norm(x), i)[0]
                    x = x + m.mlp(norm(x), i)
            wrong[kind] = x if kind == "final" else norm(x)
        h.expect_matrix(h.run("hidden", directory, *ids, quiet=True), m.hidden(ids), [
            ("without the final normalization", wrong["final"]), ("without the residual connections", wrong["residual"]),
            ("if the MLP gets the same input as the attention", wrong["parallel"]), ("without normalizing the input of the attention and the MLP", wrong["prenorm"])],
            ("token", "number"))


def test_lg4(h):
    for _ in range(4):
        directory, m, _ = h.small(scale=1.6)
        ids = h.ids(2, 12)
        y = m.logits(ids)
        order = np.argsort(-y)[:5]
        p = softmax(y)
        result = h.run("next", directory, *ids)
        actual = h.matrix(result, 5, 3)
        raw = m.hidden(ids)[-1] @ m.head.T
        hint = ""
        if np.allclose(actual[:, 1], np.sort(raw)[::-1][:5], atol=0.01) and not np.allclose(raw[order], y[order], atol=0.01):
            hint = "These are the logits without the soft cap."
        elif np.allclose(actual[:, 1], np.sort(m.logits(ids, last=False)[0])[::-1][:5], atol=0.01):
            hint = "These are the logits after the first token. The prediction for what comes next is at the last one."
        for i, token in enumerate(order):
            want = f"{token} {y[token]:.4f} {p[token]:.4f}"
            if int(actual[i, 0]) != token or abs(actual[i, 1] - y[token]) > 0.01 or abs(actual[i, 2] - p[token]) > TOLERANCE:
                raise TestFailed(f"Line {i + 1} is wrong.\nExpected: {want}\nReceived: {actual[i, 0]:.0f} {actual[i, 1]:.4f} {actual[i, 2]:.4f}", hint)
        h.log.success("✓ The five most likely tokens match")


def ids_note(tokenizer, prompt, out):
    return f"The prompt is these tokens: {' '.join(map(str, prompt))}\nThe reply should be these: {short(' '.join(map(str, out)))}"


def greedy_case(h, count, layers=None, config=None, prompts=("The capital of", "Once upon a time", "1 + 1 =", "Hello", "In the year 1999,")):
    """A small model and a prompt whose best tokens win by a clear margin, so rounding can't change them."""
    best = None
    for _ in range(25):
        directory, m, tokenizer = h.small(layers, config=config)
        text = h.rng.choice(prompts)
        prompt = [tokenizer.special["<|bos|>"], *tokenizer.encode(text)]
        out, gap = m.greedy(prompt, count, tokenizer.stop)
        score = (gap > 5e-4, len(set(out)))
        if best is None or score > best[0]:
            if best:
                shutil.rmtree(best[1][0])
            best = (score, (directory, m, tokenizer, text, prompt, out))
        else:
            shutil.rmtree(directory)
        if best[0][0] and best[0][1] >= min(8, count // 2):
            break
    return best[1]


def test_gn5(h):
    for count in (1, 12, 25):
        directory, m, tokenizer, text, prompt, out = greedy_case(h, count)
        h.expect_text(h.run("generate", directory, count, text), tokenizer.decode_bytes(out), ids_note(tokenizer, prompt, out))
    tokenizer = h.tokenizer()
    h.log.plain("This model stops by itself, by generating <|assistant_end|>")
    said = tokenizer.encode(" the end")
    directory, config, weights = h.scripted(tokenizer, said)
    # Start the chain from the last token of the prompt instead.
    last = tokenizer.encode("Say")[-1]
    weights["lm_head.weight"][said[0], last] = 1
    directory = h.save(config, weights, tokenizer, "stops")
    h.expect_text(h.run("generate", directory, 20, "Say"), b" the end")


def distribution(y, temperature, top_k):
    y = y / temperature
    if top_k and top_k < len(y):
        y = np.where(y < np.partition(y, -top_k)[-top_k], -np.inf, y)
    return softmax(y)


def chi_square(h, counts, probabilities, total, what):
    """Compares counts (dict) with probabilities (dict). Fails about once in a million runs by chance."""
    stat, bins, rest_p, rest_n = 0.0, 0, 1.0, total
    for key, p in sorted(probabilities.items(), key=lambda kv: -kv[1]):
        if p * total < 8:
            break
        n = counts.get(key, 0)
        stat += (n - p * total) ** 2 / (p * total)
        bins, rest_p, rest_n = bins + 1, rest_p - p, rest_n - n
    if rest_p * total >= 8:
        stat += (rest_n - rest_p * total) ** 2 / (rest_p * total)
        bins += 1
    df = max(bins - 1, 1)
    limit = df * (1 - 2 / (9 * df) + 5.0 * math.sqrt(2 / (9 * df))) ** 3
    if stat > limit:
        rows = [f"  {'token' if ',' not in str(k) else 'tokens'} {k}: expected {p:6.1%}, got {counts.get(k, 0) / total:6.1%}"
                for k, p in sorted(probabilities.items(), key=lambda kv: -kv[1])[:8]]
        raise TestFailed(f"{what} don't follow the model's probabilities", "\n".join(rows))
    h.log.success(f"✓ {total} samples follow the model's probabilities")


def test_sm6(h):
    total = 3000
    for temperature, top_k in ((1.0, 0), (0.6, 0), (1.4, h.rng.randint(4, 8)), (1.0, 1)):
        directory, m, _ = h.small(1)
        ids = h.ids(2, 6)
        p = distribution(m.logits(ids), temperature, top_k)
        result = h.run("sample", directory, temperature, top_k, total, *ids, quiet=True)
        try:
            got = [int(v) for v in result.stdout.split()]
        except ValueError:
            raise TestFailed("Expected one token id per line")
        if len(got) != total:
            raise TestFailed(f"Expected {total} token ids, got {len(got)}")
        counts = {t: got.count(t) for t in set(got)}
        impossible = [t for t in counts if not 0 <= t < len(p) or p[t] == 0]
        if impossible:
            raise TestFailed(f"Token {impossible[0]} was sampled, but it isn't among the {top_k} most likely ones" if top_k else f"There is no token {impossible[0]}")
        chi_square(h, counts, {i: float(v) for i, v in enumerate(p) if v > 0}, total, "The samples")
    directory, m, _ = h.small(1)
    runs = [h.run("sample", directory, 1.0, 0, 20, 1, 2, 3, quiet=True).stdout for _ in range(2)]
    if runs[0] == runs[1]:
        raise TestFailed("Two runs gave exactly the same 20 samples. Use a different random seed every time")
    h.log.success("✓ Two runs give different samples")


def test_kv7(h):
    for count in (12, 30):
        directory, m, tokenizer, text, prompt, out = greedy_case(h, count)
        h.expect_text(h.run("generate", directory, count, text), tokenizer.decode_bytes(out), ids_note(tokenizer, prompt, out))
    h.log.info("Now with a bigger model, to see how the time grows with the length of the text")
    config = Config(256, 4, 4, 2, 521)
    directory, m, tokenizer, text, prompt, out = greedy_case(h, 320, config=config, prompts=("Hello",))
    short_run, long_run, limit = 40, 320, 20
    # Threads that wait for each other can use a lot of processor time on a busy computer, so the usual libraries get only one.
    env = {f"{library}_NUM_THREADS": "1" for library in ("OPENBLAS", "OMP", "MKL", "RAYON")} | {"VECLIB_MAXIMUM_THREADS": "1"}
    hint = "It looks like every new token still goes through the model together with all the tokens before it."
    times = {1: math.inf, short_run: math.inf, long_run: math.inf}
    # Anything that disturbs a measurement makes it longer, so the shortest one of each length counts.
    for attempt in range(3):
        for count in (1, short_run) * 3 + (long_run,):
            try:
                result = h.run("generate", directory, count, text, quiet=True, timeout=60, env=env)
            except TimedOut as e:
                raise TestFailed(str(e), hint if count == long_run else "")
            h.expect_text(result, tokenizer.decode_bytes(out[:count]), ids_note(tokenizer, prompt, out[:count]))
            times[count] = min(times[count], result.cpu)
        ratio = (times[long_run] - times[1]) / max(times[short_run] - times[1], 0.02)
        h.log.plain(f"Processor time: {times[1]:.2f} s for 1 token, {times[short_run]:.2f} s for {short_run} and {times[long_run]:.2f} s for {long_run}. "
                    f"That's {ratio:.1f} times as much for {long_run} tokens as for {short_run}, without the start")
        if ratio <= limit or (attempt and ratio > 2 * limit):
            break
        if attempt < 2:
            h.log.plain("That's a lot. Measuring again, to be sure")
    if ratio > limit:
        raise TestFailed(f"{long_run // short_run} times as many tokens should take roughly {long_run // short_run} times as much processor time", hint)
    h.log.success("✓ The time grows with the number of tokens, not with its square")


# ---------------------------------------------------------------------- the chat

def chat_ids(tokenizer, turns):
    """turns: (user text, reply ids or None for the last one)"""
    s, out = tokenizer.special, [tokenizer.special["<|bos|>"]]
    for text, reply in turns:
        out += [s["<|user_start|>"], *tokenizer.encode(text), s["<|user_end|>"], s["<|assistant_start|>"]]
        if reply is not None:
            out += [*reply, s["<|assistant_end|>"]]
    return out


def expect_chat(h, result, tokenizer, replies, note=""):
    want = b"".join(tokenizer.decode_bytes(r) + b"\n" for r in replies)
    got = result.stdout if result.stdout.endswith(b"\n") else result.stdout + b"\n"
    if got != want:
        raise TestFailed(f"Expected: {show(want)}\nReceived: {show(got)}", note)
    h.log.success(f"✓ {len(replies)} repl{'ies' if len(replies) != 1 else 'y'} match")


def test_ch8(h):
    tokenizer = h.tokenizer()
    said = tokenizer.encode("Hi! I'm a model")
    directory, *_ = h.scripted(tokenizer, said)
    expect_chat(h, h.run("chat", directory, 30, stdin="Hello\nWho are you?\n"), tokenizer, [said, said])
    questions = ["Why is the sky blue?", "Tell me more", "Hello", "What is 2 + 2?", "Thanks!", "Write a poem"]
    for turns, count in ((1, 12), (3, 10)):
        for _ in range(30):
            directory, m, tokenizer = h.small()
            texts, history, ok = h.rng.sample(questions, turns), [], True
            for text in texts:
                prompt = chat_ids(tokenizer, history + [(text, None)])
                reply, gap = m.greedy(prompt, count, tokenizer.stop)
                history.append((text, reply))
                ok &= gap > 5e-4 and b"\n" not in tokenizer.decode_bytes(reply)
            if ok:
                break
            shutil.rmtree(directory)
        note = "For the last reply, the model should have read these tokens:\n" + " ".join(map(str, prompt))
        expect_chat(h, h.run("chat", directory, count, stdin="".join(t + "\n" for t in texts)), tokenizer, [r for _, r in history], note)


def test_tl9(h):
    tokenizer = h.tokenizer()
    s = tokenizer.special
    r = h.rng
    # The scripted model can't say a token twice, so no digit appears twice.
    w, x, y, z = r.sample("1256789", 4)
    a, b = int(w + x), int(y + z)
    cases = [(f"{a}+{b}", str(a + b)), (f"{a}*{b}", str(a * b)), ("7/2", "3.5"), (f"({a}-3)*4", str((a - 3) * 4)), ("20-6/3", "18"), ("0.5*9", "4.5"), ("1/0", None), ("8 +", None)]
    for expression, answer in cases:
        tokens = [s["<|python_start|>"], *tokenizer.encode(expression), s["<|python_end|>"]]
        before, after = tokenizer.encode(" the"), tokenizer.encode(" of")
        chain = before + tokens + ([s["<|output_end|>"]] if answer is not None else []) + after
        directory, *_ = h.scripted(tokenizer, chain)
        output = [s["<|output_start|>"], *tokenizer.encode(answer), s["<|output_end|>"]] if answer is not None else []
        reply = before + tokens + output + after
        note = f"After the model writes {expression!r}, your program should continue with these tokens: {' '.join(map(str, output))}" if answer is not None \
            else f"{expression!r} has no result, so your program shouldn't add anything"
        expect_chat(h, h.run("chat", directory, 60, stdin="Calculate\n"), tokenizer, [reply], note)
    h.log.plain("Now the reply is cut off, because it reaches the maximum length after the calculation")
    tokens = [s["<|python_start|>"], *tokenizer.encode(f"{a}+{b}"), s["<|python_end|>"]]
    after = tokenizer.encode(" of the and to in")
    directory, *_ = h.scripted(tokenizer, [*tokens, s["<|output_end|>"], *after])
    output = [s["<|output_start|>"], *tokenizer.encode(str(a + b)), s["<|output_end|>"]]
    reply = [*tokens, *output, *after[:2]]
    expect_chat(h, h.run("chat", directory, len(reply), stdin="Calculate\n"), tokenizer, [reply],
                f"With at most {len(reply)} tokens, the reply is: {' '.join(map(str, reply))}\nThe result that your program adds counts too: {' '.join(map(str, output))}")


def test_nc0(h):
    if not os.path.exists(os.path.join(REAL_MODEL, "tokenizer.txt")):
        raise TestFailed(f"The real model isn't in {REAL_MODEL} yet",
                         "Download it with ./download_model.sh (1.1 GB). It's stored outside your repository.")
    with open(os.path.join(HERE, "real.json"), encoding="utf-8") as f:
        cases = json.load(f)
    for case in cases:
        result = h.run("chat", REAL_MODEL, case["max_tokens"], stdin="".join(q + "\n" for q in case["user"]), timeout=100)
        want = "".join(r + "\n" for r in case["assistant"])
        got = result.stdout.decode("utf-8", "replace")
        if got.rstrip("\n") != want.rstrip("\n"):
            raise TestFailed(f"Expected: {want!r}\nReceived: {got!r}")
        h.log.success(f"✓ The replies match ({result.seconds:.1f} s)")


# ------------------------------------------------------------------- watermarks

def color(u):
    return "green" if u < 0.5 else "red"


def random_key(h):
    return h.rng.randrange(2**63, 2**64)


def test_wm1(h):
    for key, before, count in ((0, 1, 1), (h.rng.randrange(1000), 1, 4), (random_key(h), 1, 6), (random_key(h), 4, 6)):
        previous = [h.rng.randrange(65536) for _ in range(before)]
        tokens = [h.rng.randrange(65536) for _ in range(count)]
        x, steps = nano.mix(key), [f"  mix(key) = {nano.mix(key):#018x}"]
        for t in (*previous, tokens[0]):
            x = nano.mix((x + t) % 2**64)
            steps.append(f"  mix(h + {t}) = {x:#018x}")
        steps = "These are the values of h for the first token:\n" + "\n".join(steps)
        result = h.run("secret", key, ",".join(map(str, previous)), *tokens)
        lines = result.stdout.decode("utf-8", "replace").splitlines()
        if len(lines) != count:
            raise TestFailed(f"Expected {count} line{'s' * (count != 1)}, one for each token, got {len(lines)}", steps)
        for line, token in zip(lines, tokens):
            u, parts = nano.secret(key, previous, token), line.split()
            try:
                right = len(parts) == 2 and abs(float(parts[0]) - u) < 1e-4 and parts[1] == color(u)
            except ValueError:
                right = False
            if not right:
                raise TestFailed(f"The line for token {token} is wrong.\nExpected: {u:.6f} {color(u)}\nReceived: {short(line)}", steps)
        h.log.success(f"✓ {count} secret number{'s' * (count != 1)} and color{'s' * (count != 1)} match")


def write_with(m, prompt, count, stop, choose):
    """choose(text, logits) returns (token, how clearly it won). Returns (tokens, smallest margin)."""
    cache, text, ids, margin = Cache(m.config.layers), list(prompt), list(prompt), math.inf
    while len(text) < len(prompt) + count:
        token, clear = choose(text, m.logits(ids, cache))
        margin = min(margin, clear)
        if token in stop:
            break
        text.append(token)
        ids = [token]
    return text[len(prompt):], margin


def winner(scores, relative=False):
    second, best = np.partition(scores, -2)[-2:]
    return int(scores.argmax()), (best - second) / (abs(best) if relative else 1)


def green_choice(key, bonus, before=1, sign=1):
    def choose(text, y):
        green = np.array([nano.secret(key, text[-before:] if before else [], t) < 0.5 for t in range(len(y))])
        return winner(y + sign * bonus * green)
    return choose


def invisible_choice(key, temperature, top_k, before=4, power=True):
    def choose(text, y):
        p = distribution(y, temperature, top_k)
        logs = np.log([nano.secret(key, text[-before:], t) for t in range(len(y))])
        with np.errstate(divide="ignore"):
            return winner(logs / p if power else logs + np.log(p), relative=True)
    return choose


def expect_choices(h, result, tokenizer, prompt, out, mistakes):
    got = result.stdout.rstrip(b"\n")
    hint = next((text for text, wrong in mistakes if wrong != out and got == tokenizer.decode_bytes(wrong)), None)
    h.expect_text(result, tokenizer.decode_bytes(out), (f"That's the text you get {hint}.\n" if hint else "") + ids_note(tokenizer, prompt, out))


def clear_case(h, count, choice, limit):
    """A model whose choices are clear, so rounding can't change them. choice() makes a new rule each time."""
    for _ in range(60):
        directory, m, tokenizer = h.small(h.rng.choice([1, 2]))
        text = h.rng.choice(("The capital of", "Once upon a time", "1 + 1 =", "Hello", "In the year 1999,"))
        prompt, options = [tokenizer.special["<|bos|>"], *tokenizer.encode(text)], choice()
        out, margin = write_with(m, prompt, count, tokenizer.stop, options[-1])
        if margin > limit and len(out) == count and out != m.greedy(prompt, count, tokenizer.stop)[0]:
            return directory, m, tokenizer, text, prompt, out, options
        shutil.rmtree(directory)
    raise TestFailed("The tester couldn't make a suitable model. Please run it again")


def test_wm2(h):
    for bonus, count in ((2.0, 12), (0.5, 20), (h.rng.choice([1.0, 1.5, 3.0]), 25)):
        def choice():
            key = random_key(h)
            return key, green_choice(key, bonus)
        directory, m, tokenizer, text, prompt, out, (key, _) = clear_case(h, count, choice, 5e-4)
        other = lambda rule: write_with(m, prompt, count, tokenizer.stop, rule)[0]  # noqa: E731
        expect_choices(h, h.run("watermark", directory, key, bonus, count, text), tokenizer, prompt, out, [
            ("without the bonus", m.greedy(prompt, count, tokenizer.stop)[0]),
            ("if the red tokens get the bonus", other(green_choice(key, -bonus))),
            ("if the color depends only on the token, and not on the previous one", other(green_choice(key, bonus, before=0))),
            ("if the color depends on the last 4 tokens instead of one", other(green_choice(key, bonus, before=4)))])


def plain_words(tokenizer):
    """Tokens like " the". A text made of them always splits into the same tokens again."""
    return [i for i, t in enumerate(tokenizer.tokens) if len(t) > 2 and t[:1] == b" " and t[1:].isalpha() and t.isascii()]


def written_text(h, tokenizer, count, choose):
    """Random words, each chosen from 12 possible ones."""
    words, ids = plain_words(tokenizer), []
    while len(ids) < count:
        options = h.rng.sample(words, 12)
        ids.append(choose(ids, options))
    return tokenizer.decode_bytes(ids).decode()


def tokenizer_only(h):
    tokenizer, directory = h.tokenizer(4096), h.path("tokenizer")
    os.makedirs(directory)
    tokenizer.save(directory)
    return tokenizer, directory


def sample_texts(h, tokenizer, key, choose):
    """(description, text) pairs. choose(key) returns a rule for written_text."""
    without = lambda ids, options: options[0]  # noqa: E731
    marked = written_text(h, tokenizer, 90, choose(key))
    edited = marked.split(" ")
    for i in h.rng.sample(range(1, len(edited)), 15):
        edited[i] = h.rng.choice(["water", "Hello", "seven", "it's", "naïve", "(maybe)"])
    line = written_text(h, tokenizer, 9, choose(key))
    return [("a text with the watermark", marked), ("a text without a watermark", written_text(h, tokenizer, 70, without)),
            ("a text with a different key", written_text(h, tokenizer, 80, choose(random_key(h)))), ("the first text, after someone replaced 15 words", " ".join(edited)),
            ("a song that repeats the same line 8 times", line * 8), ("a short text with punctuation", h.rng.choice(SENTENCES[:4]) + " " + h.rng.choice(SENTENCES[9:10]))]


def expect_report(h, result, names, expected, mistakes, note):
    """Lines like "z: 4.93". expected and mistakes: lists of numbers."""
    text = result.stdout.decode("utf-8", "replace")
    pattern = r"\s*\n".join(names) + r"\s*"
    match = re.fullmatch(pattern.replace("#", r"(-?\d+(?:\.\d+)?)"), text)
    values = iter(expected)
    layout = re.sub("#", lambda _: f"{v:.2f}" if isinstance(v := next(values), float) else str(v), "\n".join(names))
    if not match:
        raise TestFailed(f"Expected the output to look like this:\n{layout}\nReceived:\n{short(text)}")
    got = [float(v) for v in match.groups()]
    close = lambda numbers: all(abs(a - b) <= 0.011 for a, b in zip(got, numbers))  # noqa: E731
    if not close(expected):
        hint = next((f"These are the numbers you get {m}.\n" for m, wrong in mistakes if close(wrong)), "")
        raise TestFailed(f"Expected:\n{layout}\nReceived:\n{text.rstrip()}", hint + note)
    h.log.success("✓ " + layout.replace("\n", ", "))


def z_green(u):
    return [int((u < 0.5).sum()), len(u), (float((u < 0.5).sum()) - len(u) / 2) / (math.sqrt(len(u)) / 2)]


def test_wm3(h):
    key = random_key(h)
    tokenizer, directory = tokenizer_only(h)

    def choose(k):
        return lambda ids, options: next((t for t in options[:3] if ids and nano.secret(k, ids[-1:], t) < 0.5), options[0])
    for what, text in sample_texts(h, tokenizer, key, choose):
        h.log.info(f"Checking {what}")
        ids = tokenizer.encode(text)
        expect_report(h, h.run("detect", directory, key, text), ["green: # of #", "z: #"], z_green(nano.text_secrets(key, ids, 1)), [
            ("if you count repeated pairs every time", z_green(nano.text_secrets(key, ids, 1, repeats=True))),
            ("if you count every different token once, instead of every different pair", z_green(np.array([nano.secret(key, [a], b) for a, b in {b: (a, b) for a, b in reversed(list(zip(ids, ids[1:])))}.values()]))),
            ("if you count the red ones", z_green(1 - nano.text_secrets(key, ids, 1) - 1e-17))], "The text has these tokens: " + short(" ".join(map(str, ids))))


def test_wm4(h):
    for temperature, top_k, count in ((1.0, 0, 12), (0.8, 50, 20), (1.3, h.rng.randint(4, 8), 25)):
        def choice():
            key = random_key(h)
            return key, invisible_choice(key, temperature, top_k)
        directory, m, tokenizer, text, prompt, out, (key, _) = clear_case(h, count, choice, 5e-3)
        other = lambda rule: write_with(m, prompt, count, tokenizer.stop, rule)[0]  # noqa: E731
        expect_choices(h, h.run("invisible", directory, key, temperature, top_k, count, text), tokenizer, prompt, out, [
            ("without the secret numbers", m.greedy(prompt, count, tokenizer.stop)[0]),
            ("if the secret numbers depend on only one previous token", other(invisible_choice(key, temperature, top_k, before=1))),
            ("if you ignore the temperature and k", other(invisible_choice(key, 1.0, 0))),
            ("if you ignore k", other(invisible_choice(key, temperature, 0))),
            ("if you multiply u with p", other(invisible_choice(key, temperature, top_k, power=False)))])


def z_points(u):
    points = float(-np.log(1 - u).sum())
    return [len(u), points, (points - len(u)) / math.sqrt(len(u))]


def test_wm5(h):
    key = random_key(h)
    tokenizer, directory = tokenizer_only(h)

    def choose(k):
        return lambda ids, options: max(options[:4], key=lambda t: nano.secret(k, ids[-4:], t))
    for what, text in sample_texts(h, tokenizer, key, choose):
        h.log.info(f"Checking {what}")
        ids = tokenizer.encode(text)
        expect_report(h, h.run("detect-invisible", directory, key, text), ["tokens: #", "points: #", "z: #"], z_points(nano.text_secrets(key, ids, 4)), [
            ("if you count repetitions every time", z_points(nano.text_secrets(key, ids, 4, repeats=True))),
            ("with one previous token instead of 4", z_points(nano.text_secrets(key, ids, 1))),
            ("with -ln(u)", z_points(1 - nano.text_secrets(key, ids, 4)))], "The text has these tokens: " + short(" ".join(map(str, ids))))


# ----------------------------------------------------------- speculative decoding

def noisy(h, m, tokenizer, amount):
    """A draft model that mostly agrees with m: the same weights plus noise."""
    names = {"model.embed_tokens.weight": m.embed, "lm_head.weight": m.head}
    for i, layer in enumerate(m.layers):
        names.update({f"model.layers.{i}.{k}.weight": a for k, a in layer.items()})
    weights = {n: nano.round_bf16((a + h.np.normal(0, 1, a.shape) * amount * a.std()).astype(np.float32)) for n, a in names.items()}
    weights["lm_head.weight"][len(tokenizer.tokens):] *= 0.05
    return h.save(m.config, weights, tokenizer, "draft"), Model(m.config, weights)


def test_ck1(h):
    for right in (0, 2, 5, 3):
        directory, m, tokenizer, text, prompt, out = greedy_case(h, 6)
        out = out + [0] * (6 - len(out))
        guess = out[:right] + [(t + h.rng.randint(1, 400)) % 512 for t in out[right:5]]
        if right == 3:
            guess[4] = out[4]  # right again after a mistake: it doesn't count
        result = h.run("check", directory, ",".join(map(str, prompt)), ",".join(map(str, guess)))
        h.expect_lines(result, [f"accepted: {right}", f"next: {out[right]}"], f"On its own, the model continues with: {' '.join(map(str, out))}")


def speculate(m, draft, prompt, k, count, stop):
    """Returns (tokens, target passes after the first one, smallest gap)."""
    out, gap = m.greedy(prompt, count, stop)
    ended = len(out) < count
    full = out + ([-1] if ended else [])  # -1: the stop token
    produced, passes = 1, 0
    while produced < len(full):
        size = min(k, count - produced - 1)
        ids, right = prompt + out[:produced], 0
        for _ in range(size):
            y = draft.logits(ids)
            second, best = np.partition(y, -2)[-2:]
            gap = min(gap, best - second)
            token = int(y.argmax())
            want = full[produced + right] if produced + right < len(full) else None
            if token in stop and want == -1:
                right += 1
                break
            if token != want:
                break
            right += 1
            ids = ids + [token]
        passes += 1
        produced += right + 1
    return out, passes, gap


def test_sd2(h):
    kinds = [("the draft model is a copy of the big one, so every guess is right", 0.0, 4, 26),
             ("the draft model often agrees with the big one", 0.12, 3, 24), ("the draft model often agrees with the big one", 0.12, 5, 30),
             ("the draft model has nothing to do with the big one", 3.0, 4, 14)]
    for text, amount, k, count in kinds:
        for _ in range(30):
            directory, m, tokenizer, prompt_text, prompt, out = greedy_case(h, count, layers=2)
            draft_dir, draft = noisy(h, m, tokenizer, amount)
            out, passes, gap = speculate(m, draft, prompt, k, count, tokenizer.stop)
            if gap > 5e-4 and len(out) == count and (amount != 0.12 or count / (k + 1) * 1.2 < passes < count * 0.8):
                break
        h.log.info(f"Here, {text}")
        result = h.run("speculate", directory, draft_dir, k, count, prompt_text)
        body, _, last = result.stdout.rstrip(b"\n").rpartition(b"\n")
        if not last.startswith(b"passes: ") or not last[8:].strip().isdigit():
            raise TestFailed(f'Expected the last line to be "passes: <number>", got {show(last)}')
        want = tokenizer.decode_bytes(out)
        if body != want:
            raise TestFailed(f"Expected: {show(want)}\nReceived: {show(body)}", "The text has to be exactly what the big model writes on its own.\n" + ids_note(tokenizer, prompt, out))
        got = int(last[8:])
        if not passes - 1 <= got <= passes + 1:
            raise TestFailed(f"Expected {passes} passes through the big model after the first one, got {got}",
                             f"Without a draft model, it would take {count - 1}.")
        h.log.success(f"✓ The right text, with {got} passes instead of {count - 1}")


def test_ss3(h):
    total, count = 1500, 2
    for k, amount in ((1, 0.35), (3, 0.35), (2, 3.0)):
        config = Config(48, 1, 4, 2, 521)
        directory, m, tokenizer = h.small(config=config, scale=1.3)
        draft_dir, draft = noisy(h, m, tokenizer, amount)
        ids = h.ids(2, 4, 512)
        first = distribution(m.logits(ids), 1.0, 0)
        joint, accept = {}, []
        for a in range(len(first)):
            if first[a] * total > 1:
                for b, p in enumerate(distribution(m.logits(ids + [a]), 1.0, 0)):
                    joint[f"{a},{b}"] = first[a] * p
        result = h.run("speculative-sample", directory, draft_dir, k, total, count, *ids, quiet=True, timeout=60)
        lines = result.stdout.decode("utf-8", "replace").split("\n")
        while lines and not lines[-1]:
            lines.pop()
        words = lines.pop().split() if lines else []
        if len(words) != 4 or words[0] != "accepted:" or words[2] != "of" or not (words[1] + words[3]).isdigit():
            raise TestFailed('Expected the last line to be "accepted: <number> of <number>"')
        if len(lines) != total or any(len(line.split()) != count for line in lines):
            raise TestFailed(f"Expected {total} lines with {count} token ids each, and then the accepted line")
        samples = [",".join(line.split()) for line in lines]
        singles = [s.split(",")[0] for s in samples]
        chi_square(h, {t: singles.count(t) for t in set(singles)}, {str(i): float(p) for i, p in enumerate(first)}, total, "The first tokens")
        chi_square(h, {t: samples.count(t) for t in set(samples)}, joint, total, "The pairs of tokens")
        accepted, tried = int(words[1]), int(words[3])
        # The chance to accept a guess at the first position is the overlap of the two distributions.
        overlap = float(np.minimum(first, distribution(draft.logits(ids), 1.0, 0)).sum())
        h.log.plain(f"Your program accepted {accepted} of {tried} guesses")
        if tried < total:
            raise TestFailed(f"Only {tried} guesses for {total} continuations: guess at least one token for each")
        if k == 1:
            expected = overlap
            margin = 6 * math.sqrt(0.25 / tried) + 0.02
            if abs(accepted / tried - expected) > margin:
                raise TestFailed(f"Expected to accept about {expected:.0%} of the guesses, got {accepted / tried:.0%}")
            h.log.success(f"✓ About {expected:.0%} of the guesses should be accepted")


# ------------------------------------------------------------------ quantization

def quantized(weights):
    """name -> (dtype, shape, bytes), with one scale for each row."""
    out = {}
    for name, a in weights.items():
        a = a.astype(np.float64)
        scale = np.abs(a).max(axis=1) / 127
        scale[scale == 0] = 1
        out[name] = ("I8", a.shape, np.rint(a / scale[:, None]).astype(np.int8).tobytes())
        out[name.replace(".weight", ".scale")] = ("F32", scale.shape, scale.astype("<f4").tobytes())
    return out


def save_quantized(h, config, weights, tokenizer):
    directory = h.save(config, {}, tokenizer, "quantized", "F32")
    q = quantized(weights)
    nano.write_safetensors(os.path.join(directory, "model.safetensors"), q, h.rng)
    restored = {n: (np.frombuffer(q[n][2], np.int8).reshape(q[n][1]) * np.frombuffer(q[n.replace(".weight", ".scale")][2], "<f4").astype(np.float64)[:, None]) for n in weights}
    return directory, Model(config, restored)


def test_qz1(h):
    for i in range(3):
        tokenizer = h.tokenizer()
        config = h.config()
        weights = h.weights(config)
        if i == 1:
            weights["lm_head.weight"][3] = 0
        directory, target = h.save(config, weights, tokenizer), h.path("quantized")
        h.run("quantize", directory, target)
        path = os.path.join(target, "model.safetensors")
        for name in ("config.json", "tokenizer.txt", "special_tokens.json", "model.safetensors"):
            if not os.path.exists(os.path.join(target, name)):
                raise TestFailed(f"{name} is missing in the new directory")
        try:
            got = nano.read_safetensors(path)
        except Exception as e:
            raise TestFailed(f"The new model.safetensors isn't a valid file: {e}")
        want = quantized(weights)
        if set(got) != set(want):
            missing, extra = sorted(set(want) - set(got)), sorted(set(got) - set(want))
            raise TestFailed(f"Missing tensors: {', '.join(missing[:4]) or 'none'}\nUnexpected tensors: {', '.join(extra[:4]) or 'none'}")
        for name in sorted(want, key=lambda n: (not n.endswith(".scale"), n)):
            dtype, shape, raw = want[name]
            if got[name][0] != dtype or got[name][1] != shape:
                raise TestFailed(f"{name} should be {dtype} with shape {'x'.join(map(str, shape))}, got {got[name][0]} with {'x'.join(map(str, got[name][1]))}")
            if len(got[name][2]) != len(raw):
                raise TestFailed(f"{name} should have {len(raw)} bytes of data, got {len(got[name][2])}")
            a, b = np.atleast_2d(nano.to_array(*got[name]).astype(np.float64)), np.atleast_2d(nano.to_array(*want[name]).astype(np.float64))
            if dtype == "F32" and not np.allclose(a, b, rtol=1e-4, atol=0):
                j = int(np.argmax(~np.isclose(a, b, rtol=1e-4, atol=0)))
                raise TestFailed(f"Scale {j} of {name} is wrong.\nExpected: {b.flat[j]:.6g}\nReceived: {a.flat[j]:.6g}")
            # Values exactly between two integers may round either way.
            if dtype == "I8":
                scale = nano.to_array(*want[name.replace(".weight", ".scale")]).astype(np.float64)[:, None]
                bad = np.abs(weights[name].astype(np.float64) / scale - a) > 0.501
                if bad.any():
                    r, c = np.argwhere(bad)[0]
                    raise TestFailed(f"{name} is wrong in row {r}, column {c}.\nExpected: {b[r, c]:.0f}\nReceived: {a[r, c]:.0f}")
        old = os.path.getsize(os.path.join(directory, "model.safetensors"))
        h.log.success(f"✓ All {len(want)} tensors match ({old:,} bytes before, {os.path.getsize(path):,} now)")


def test_qr2(h):
    for count in (12, 25):
        for _ in range(30):
            directory, m, tokenizer = h.small()
            weights = Model.load(directory, np.float32)
            names = {"model.embed_tokens.weight": weights.embed, "lm_head.weight": weights.head}
            for i, layer in enumerate(weights.layers):
                names.update({f"model.layers.{i}.{k}.weight": a for k, a in layer.items()})
            target, q = save_quantized(h, m.config, names, tokenizer)
            prompt = [tokenizer.special["<|bos|>"], *tokenizer.encode("The capital of")]
            out, gap = q.greedy(prompt, count, tokenizer.stop)
            if gap > 5e-4 and len(set(out)) >= 5:
                break
        h.expect_text(h.run("generate", target, count, "The capital of"), tokenizer.decode_bytes(out), ids_note(tokenizer, prompt, out))
    h.log.info("Now with a bigger model, to see how much memory it takes")
    tokenizer = h.tokenizer()
    config = Config(768, 12, 12, 12, tokenizer.vocab)
    target = h.save(config, {}, tokenizer, "big-quantized", "F32")
    size = sum(math.prod(shape) for shape in shapes(config).values()) * 4
    # In a process of its own: on Linux, the peak memory of a new process starts with that of its parent.
    child = os.fork()
    if child == 0:
        try:
            noise = h.np.normal(0, 1 / math.sqrt(768), 4_000_003).astype(np.float32)
            weights = {n: np.resize(np.roll(noise, h.rng.randrange(1000)), shape) for n, shape in shapes(config).items()}
            nano.write_safetensors(os.path.join(target, "model.safetensors"), quantized(weights))
            os._exit(0)
        finally:
            os._exit(1)
    if os.waitpid(child, 0)[1] != 0:
        raise RuntimeError("couldn't write the big model (is the disk full?)")
    result = h.run("generate", target, 4, "Hello", quiet=True, timeout=60)
    os.remove(os.path.join(target, "model.safetensors"))
    h.log.plain(f"The weights take {size / 1e6:.0f} MB as 32-bit floats. Your program used {result.peak / 1e6:.0f} MB in total")
    if result.peak > 0.75 * size:
        raise TestFailed(f"Expected at most {0.75 * size / 1e6:.0f} MB", "Keep the weights as 8-bit integers in memory, and convert only what you need at the moment.")
    h.log.success("✓ The weights stay small in memory")


def shapes(c):
    k = c.kv_heads * c.head_dim
    out = {"lm_head.weight": (c.vocab, c.dim), "model.embed_tokens.weight": (c.vocab, c.dim)}
    for i in range(c.layers):
        p = f"model.layers.{i}."
        out.update({p + "mlp.fc1.weight": (4 * c.dim, c.dim), p + "mlp.fc2.weight": (c.dim, 4 * c.dim), p + "self_attn.k_proj.weight": (k, c.dim),
                    p + "self_attn.o_proj.weight": (c.dim, c.dim), p + "self_attn.q_proj.weight": (c.dim, c.dim), p + "self_attn.v_proj.weight": (k, c.dim)})
    return out


def test_ls3(h):
    for text in ("The quick brown fox jumps over the lazy dog.", h.rng.choice(SENTENCES[2:6]), "Hi"):
        directory, m, tokenizer = h.small()
        ids = [tokenizer.special["<|bos|>"], *tokenizer.encode(text)]
        y = m.logits(ids, last=False)
        logp = np.log(softmax(y))
        loss = -np.mean([logp[i, t] for i, t in enumerate(ids[1:])])
        shifted = -np.mean([logp[i, t] for i, t in enumerate(ids)])
        result = h.run("loss", directory, text)
        h.expect_matrix(Result(0, result.stdout.replace(b"loss:", b"")), np.array([loss]), [
            ("if you compare each prediction with its own token instead of the one after it", np.array([shifted])),
            ("with base 2 logarithms", np.array([loss / math.log(2)])), ("if you add up the losses instead of averaging", np.array([loss * (len(ids) - 1)]))])


# ------------------------------------------------------------------- the GPU

class Library:
    """The player's gpu/kernels.cu, built with their gpu/build.sh."""

    def __init__(self, h):
        self.h, self.path = h, os.path.join(h.workdir, "libkernels.so")
        h.log.plain("$ gpu/build.sh libkernels.so")
        proc = subprocess.run(["sh", "gpu/build.sh", self.path], cwd=h.repo_dir, capture_output=True, text=True, errors="replace")
        h.show_output((proc.stdout + proc.stderr).encode())
        if proc.returncode != 0:
            raise TestFailed("gpu/kernels.cu doesn't compile")
        with open(self.path, "rb") as f:
            self.emulated = b"CUDA_CPU_STATS" in f.read()
        h.log.plain("Running the kernels on " + ("the CPU" if self.emulated else "your GPU"))
        self.stats = {}

    def call(self, function, *args, signature="", expect=None, index=None, mistakes=(), names=("row", "column"), tolerance=TOLERANCE):
        source, target, stats = (os.path.join(self.h.workdir, n) for n in ("in.npz", "out.npz", "stats.json"))
        for path in (target, stats):
            if os.path.exists(path):
                os.remove(path)
        np.savez(source, **{f"a{i}": np.asarray(a, dtype=np.float32) if isinstance(a, np.ndarray) else np.array(a) for i, a in enumerate(args)})
        self.h.log.plain(f"Calling {function}({signature})")
        try:
            proc = subprocess.run([sys.executable, os.path.join(HERE, "gpu_run.py"), self.path, function, source, target], capture_output=True, timeout=60,
                                  env={**os.environ, "CUDA_CPU_CHECK": "1", "CUDA_CPU_STATS": stats})
        except subprocess.TimeoutExpired:
            raise TestFailed(f"{function} didn't return within 60 seconds")
        self.h.show_output(proc.stdout, proc.stderr)
        if proc.returncode != 0:
            raise TestFailed(f"{function} crashed" if proc.returncode < 0 else f"{function} failed")
        if os.path.exists(stats):
            with open(stats) as f:
                self.stats = json.load(f)
        with np.load(target) as out:
            result = out[f"a{index}"]
        compare(self.h, result.reshape(expect.shape).astype(np.float64), expect, mistakes, names, tolerance)
        return result


def test_gp1(h):
    lib = Library(h)
    for n in (8, 256, 1000, h.rng.randint(1500, 5000), 1):
        x, factor = h.np.normal(0, 1, n), round(h.rng.uniform(-3, 3), 2)
        lib.call("scale", x, n, factor, signature=f"x, n={n}, factor={factor}", expect=np.atleast_2d(np.float32(x) * factor), index=0, names=("x", "number"))
    if lib.emulated and lib.stats["launches"] == 0:
        raise TestFailed("The numbers are right, but no kernel was launched")


def matmul_cases(h, function, lib, cases):
    for n, m, p in cases:
        a, b = h.np.normal(0, 1, (n, m)), h.np.normal(0, 1, (m, p))
        fa, fb = np.float32(a).astype(np.float64), np.float32(b).astype(np.float64)
        lib.call(function, a, b, np.full((n, p), np.nan), n, m, p, signature=f"a, b, c, n={n}, m={m}, p={p}", expect=fa @ fb, index=2)
        if lib.emulated and lib.stats["launches"] == 0:
            raise TestFailed("The numbers are right, but no kernel was launched")


def test_gp2(h):
    r = h.rng.randint
    matmul_cases(h, "matmul", Library(h), [(2, 3, 4), (16, 16, 16), (r(20, 60), r(20, 60), r(20, 60)), (1, 700, 300), (r(30, 90), 1, r(30, 90))])


def test_gp3(h):
    r, lib = h.rng.randint, Library(h)
    matmul_cases(h, "matmul_tiled", lib, [(16, 16, 16), (32, 64, 48), (r(17, 60), r(17, 60), r(17, 60)), (1, r(100, 300), r(40, 90)), (3, 5, 2)])
    if lib.emulated:
        if lib.stats["barriers"] == 0:
            raise TestFailed("The numbers are right, but the threads never waited at __syncthreads()", "Copy the tiles to __shared__ memory first, and work with the copies.")
        h.log.success("✓ The threads of a block work together")


def test_gp4(h):
    lib = Library(h)
    for rows, cols, spread, offset in ((1, 8, 1, 0), (5, 256, 1, 0), (7, h.rng.randint(300, 900), 5, 0), (3, 100, 20, 500), (3, 1000, 20, -500)):
        x = h.np.normal(0, spread, (rows, cols)) + offset
        lib.call("softmax", x, rows, cols, signature=f"x, rows={rows}, cols={cols}", expect=softmax(np.float32(x).astype(np.float64)), index=0,
                 mistakes=[("without dividing by the sum", np.exp(x - x.max(1, keepdims=True)))])


def test_gp5(h):
    lib = Library(h)
    stats = os.path.join(h.workdir, "program-stats.json")
    env = {"CUDA_CPU_STATS": stats, "CUDA_CPU_CHECK": "1"}
    for count in (12, 30):
        if os.path.exists(stats):
            os.remove(stats)
        directory, m, tokenizer, text, prompt, out = greedy_case(h, count, layers=2)
        h.expect_text(h.run("generate", directory, count, text, "--gpu", env=env, timeout=60), tokenizer.decode_bytes(out), ids_note(tokenizer, prompt, out))
        if not lib.emulated:
            continue
        if not os.path.exists(stats):
            raise TestFailed("The text is right, but your program didn't use the kernels", "Load the library in $GPU_LIBRARY and multiply the matrices there. "
                             "The scripts in .codecrafters/ build it (see the instructions).")
        with open(stats) as f:
            s = json.load(f)
        size = sum(a.size for a in m.layers[0].values()) * m.config.layers * 4 + m.head.size * 4
        h.log.plain(f"{s['launches']} launches, {s['bytes_to_device']:,} bytes copied to the GPU. The matrices take {size:,} bytes")
        if s["launches"] < count * m.config.layers * 6:
            raise TestFailed(f"Expected at least {count * m.config.layers * 6} launches: every token goes through {m.config.layers * 6} matrices or more")
        if s["bytes_to_device"] > 3 * size:
            raise TestFailed("The weights should be copied to the GPU only once", "Keep them in GPU memory between the launches.")
        h.log.success("✓ The weights were copied to the GPU once")


def test_op1(h):
    lib = Library(h)
    for queries, n, d, spread, offset in ((1, 4, 3, 1, 0), (3, 50, 16, 2, 0), (4, h.rng.randint(100, 400), 24, 4, 0), (2, 60, 8, 30, 400), (3, 90, 8, 60, -300)):
        s, v = h.np.normal(0, spread, (queries, n)) + offset, h.np.normal(0, 1, (n, d))
        s = np.sort(s, axis=1) if queries == 2 else s
        lib.call("weighted_sum", s, v, np.full((queries, d), np.nan), queries, n, d, signature=f"scores, values, out, queries={queries}, n={n}, d={d}",
                 expect=softmax(np.float32(s).astype(np.float64)) @ np.float32(v).astype(np.float64), index=2, names=("query", "number"))


def test_fa2(h):
    lib = Library(h)
    for n, d in ((1, 8), (5, 16), (h.rng.randint(40, 100), 32), (700, 32)):
        q, k = (norm(h.np.normal(0, 1, (n, d))) for _ in range(2))
        v = h.np.normal(0, 1, (n, d))
        s = q @ k.T / math.sqrt(d)
        future = np.arange(n)[None, :] > np.arange(n)[:, None]
        lib.call("flash_attention", q, k, v, np.full((n, d), np.nan), n, d, signature=f"q, k, v, out, n={n}, d={d}", index=3,
                 expect=softmax(np.where(future, -np.inf, s)) @ v, names=("token", "number"), mistakes=[
                     ("without the causal mask", softmax(s) @ v), ("without dividing by the square root of d", softmax(np.where(future, -np.inf, s * math.sqrt(d))) @ v)])
    if lib.emulated:
        needed = 4 * n * d * 4
        h.log.plain(f"The kernel used {lib.stats['peak']:,} bytes of GPU memory. The inputs and the output take {needed:,}, and all the scores would take {n * n * 4:,}")
        if lib.stats["peak"] > 1.5 * needed:
            raise TestFailed("That's too much memory", "Don't store the scores for all pairs of tokens. Work on one tile at a time.")
        h.log.success("✓ The memory grows with the number of tokens, not with its square")


STAGES = {
    "tn1": test_tn1, "wt2": test_wt2, "dc3": test_dc3, "mg4": test_mg4, "sp5": test_sp5, "tr6": test_tr6,
    "em7": test_em7, "qh8": test_qh8, "rp8": test_rp8, "at9": test_at9, "mh1": test_mh1, "ml2": test_ml2, "bk3": test_bk3, "lg4": test_lg4,
    "gn5": test_gn5, "sm6": test_sm6, "kv7": test_kv7, "ch8": test_ch8, "tl9": test_tl9, "nc0": test_nc0,
    "wm1": test_wm1, "wm2": test_wm2, "wm3": test_wm3, "wm4": test_wm4, "wm5": test_wm5,
    "ck1": test_ck1, "sd2": test_sd2, "ss3": test_ss3,
    "qz1": test_qz1, "qr2": test_qr2, "ls3": test_ls3,
    "gp1": test_gp1, "gp2": test_gp2, "gp3": test_gp3, "gp4": test_gp4, "gp5": test_gp5,
    "op1": test_op1, "fa2": test_fa2,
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
            log.error(f"The test files are in {harness.workdir}")
            log.error("Test failed")
            return 1
        shutil.rmtree(harness.workdir, ignore_errors=True)
        log.success("Test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
