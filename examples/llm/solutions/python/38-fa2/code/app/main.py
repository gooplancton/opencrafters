import ctypes
import json
import os
import random
import re
import shutil
import struct
import sys
import unicodedata

import numpy as np

# ------------------------------------------------------------ the weights file


class Weights:
    """A safetensors file. The numbers stay on disk until they're needed."""

    def __init__(self, directory):
        path = os.path.join(directory, "model.safetensors")
        with open(path, "rb") as f:
            size = struct.unpack("<Q", f.read(8))[0]
            self.header = json.loads(f.read(size))
        self.header.pop("__metadata__", None)
        self.data = np.memmap(path, mode="r", offset=8 + size)

    def raw(self, name):
        """The tensor as it's stored. BF16 has no NumPy type, so it stays uint16."""
        info = self.header[name]
        start, end = info["data_offsets"]
        kind = {"F32": "<f4", "BF16": "<u2", "I8": "i1"}[info["dtype"]]
        return self.data[start:end].view(kind).reshape(info["shape"])

    def tensor(self, name):
        x = self.raw(name)
        if self.header[name]["dtype"] == "BF16":
            return (x.astype(np.uint32) << 16).view(np.float32)
        return np.array(x)


# --------------------------------------------------------------- the tokenizer


def is_letter(c):
    return unicodedata.category(c)[0] == "L"


def is_number(c):
    return unicodedata.category(c)[0] == "N"


def is_symbol(c):
    return not (c.isspace() or is_letter(c) or is_number(c))


CONTRACTION = re.compile("'(s|d|m|t|ll|ve|re)", re.IGNORECASE)


def run_of(text, start, test):
    """The end of the longest run of characters that pass the test."""
    while start < len(text) and test(text[start]):
        start += 1
    return start


def next_chunk(text, i):
    """The end of the chunk that starts at i."""
    c, after = text[i], text[i + 1 : i + 2]
    if match := CONTRACTION.match(text, i):
        return match.end()
    if is_letter(c) or (c not in "\r\n" and not is_number(c) and after and is_letter(after)):
        return run_of(text, i + 1, is_letter)
    if is_number(c):
        return i + 2 if after and is_number(after) else i + 1
    if is_symbol(c) or (c == " " and after and is_symbol(after)):
        return run_of(text, run_of(text, i + 1, is_symbol), "\r\n".__contains__)
    end = run_of(text, i, str.isspace)
    newline = max(text.rfind("\n", i, end), text.rfind("\r", i, end))
    if newline >= 0:
        return newline + 1
    return end - 1 if end < len(text) and end - i > 1 else end


def split(text):
    i = 0
    while i < len(text):
        end = next_chunk(text, i)
        yield text[i:end]
        i = end


class Tokenizer:
    def __init__(self, directory):
        with open(os.path.join(directory, "tokenizer.txt")) as f:
            self.tokens = [bytes.fromhex(line) for line in f]
        with open(os.path.join(directory, "special_tokens.json")) as f:
            self.special = json.load(f)
        self.ids = {token: i for i, token in enumerate(self.tokens)}
        self.names = {i: name.encode() for name, i in self.special.items()}
        self.stop = {self.special["<|assistant_end|>"], self.special["<|bos|>"]}

    def decode(self, ids):
        return b"".join(self.names.get(i) or self.tokens[i] for i in ids)

    def merge(self, chunk):
        parts = [bytes([b]) for b in chunk]
        while True:
            pairs = [(self.ids[a + b], i) for i, (a, b) in enumerate(zip(parts, parts[1:])) if a + b in self.ids]
            if not pairs:
                return [self.ids[part] for part in parts]
            _, i = min(pairs)
            parts[i : i + 2] = [parts[i] + parts[i + 1]]

    def encode(self, text):
        return [i for chunk in split(text) for i in self.merge(chunk.encode())]


def train_tokenizer(text, size):
    """Yields the pair of ids that every new token consists of."""
    counts = {}
    for chunk in split(text):
        counts[chunk] = counts.get(chunk, 0) + 1
    words = [(list(chunk.encode()), n) for chunk, n in counts.items()]
    for new in range(256, size):
        pairs = {}
        for ids, n in words:
            for pair in zip(ids, ids[1:]):
                pairs[pair] = pairs.get(pair, 0) + n
        if not pairs:
            return
        best = min(pairs, key=lambda pair: (-pairs[pair], pair))
        yield best
        for ids, _ in words:
            i = 0
            while i + 1 < len(ids):
                if (ids[i], ids[i + 1]) == best:
                    ids[i : i + 2] = [new]
                i += 1


# ------------------------------------------------------------------- the model


def norm(x):
    return x / np.sqrt(np.mean(x * x, axis=-1, keepdims=True) + 1e-6)


def softmax(x):
    e = np.exp(x - x.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


class Linear:
    def __init__(self, weights, name):
        self.w = weights.tensor(name + ".weight")

    def __call__(self, x):
        return x @ self.w.T


class QuantizedLinear:
    """Keeps the weights as 8-bit integers, and converts a few rows at a time."""

    def __init__(self, weights, name):
        self.w = weights.raw(name + ".weight")
        self.scale = weights.tensor(name + ".scale")

    def __call__(self, x):
        out = np.empty((len(x), len(self.w)), np.float32)
        for i in range(0, len(self.w), 1024):
            out[:, i : i + 1024] = x @ self.w[i : i + 1024].astype(np.float32).T
        return out * self.scale


class GpuLinear:
    library = None

    def __init__(self, weights, name):
        w = np.ascontiguousarray(weights.tensor(name + ".weight"))
        if GpuLinear.library is None:
            GpuLinear.library = ctypes.CDLL(os.environ["GPU_LIBRARY"])
            GpuLinear.library.upload.restype = ctypes.c_void_p
        self.outputs, self.inputs = w.shape
        self.w = ctypes.c_void_p(self.library.upload(pointer(w), ctypes.c_size_t(w.size)))

    def __call__(self, x):
        x = np.ascontiguousarray(x, np.float32)
        out = np.empty((len(x), self.outputs), np.float32)
        self.library.linear(self.w, pointer(x), pointer(out), len(x), self.inputs, self.outputs)
        return out


def pointer(array):
    return array.ctypes.data_as(ctypes.POINTER(ctypes.c_float))


class Cache:
    """The keys and values of all the tokens so far."""

    def __init__(self, model):
        shape = (model.n_layers, model.context, model.kv_heads, model.head_dim)
        self.k, self.v = np.zeros(shape, np.float32), np.zeros(shape, np.float32)
        self.length = 0  # set it to a smaller number to forget the last tokens


class Model:
    def __init__(self, directory, gpu=False):
        with open(os.path.join(directory, "config.json")) as f:
            c = json.load(f)
        self.dim, self.n_layers = c["hidden_size"], c["num_hidden_layers"]
        self.heads, self.kv_heads = c["num_attention_heads"], c["num_key_value_heads"]
        self.context, self.head_dim = c["max_position_embeddings"], self.dim // self.heads
        half = self.head_dim // 2
        angles = np.outer(np.arange(self.context), c["rope_theta"] ** (-np.arange(half) / half))
        self.cos, self.sin = np.cos(angles).astype(np.float32), np.sin(angles).astype(np.float32)

        weights = Weights(directory)
        self.quantized = "lm_head.scale" in weights.header
        kind = GpuLinear if gpu else QuantizedLinear if self.quantized else Linear
        self.embedding = weights.raw("model.embed_tokens.weight") if self.quantized else weights.tensor("model.embed_tokens.weight")
        self.head = kind(weights, "lm_head")
        parts = ("self_attn.q_proj", "self_attn.k_proj", "self_attn.v_proj", "self_attn.o_proj", "mlp.fc1", "mlp.fc2")
        self.layers = [[kind(weights, f"model.layers.{i}.{part}") for part in parts] for i in range(self.n_layers)]

    def embed(self, ids):
        # The scales of a quantized model make no difference here: norm removes them.
        return norm(self.embedding[ids].astype(np.float32))

    def rotate(self, x, start):
        half = self.head_dim // 2
        cos, sin = (table[start : start + len(x), None] for table in (self.cos, self.sin))
        a, b = x[..., :half], x[..., half:]
        return np.concatenate([a * cos + b * sin, b * cos - a * sin], axis=-1)

    def query_heads(self, x, layer):
        return self.layers[layer][0](x).reshape(len(x), self.heads, self.head_dim)

    def queries(self, x, layer, start=0):
        return norm(self.rotate(self.query_heads(x, layer), start))

    def attention(self, x, layer, cache):
        """Returns the output and the attention weights (head, query, key)."""
        _, k_proj, v_proj, o_proj, *_ = self.layers[layer]
        start, end = cache.length, cache.length + len(x)
        q = self.queries(x, layer, start)
        cache.k[layer, start:end] = norm(self.rotate(k_proj(x).reshape(len(x), self.kv_heads, self.head_dim), start))
        cache.v[layer, start:end] = v_proj(x).reshape(len(x), self.kv_heads, self.head_dim)
        # (position, head, size) -> (head, position, size), with every key head shared by several query heads
        share = self.heads // self.kv_heads
        k = cache.k[layer, :end].transpose(1, 0, 2).repeat(share, axis=0)
        v = cache.v[layer, :end].transpose(1, 0, 2).repeat(share, axis=0)
        scores = q.transpose(1, 0, 2) @ k.transpose(0, 2, 1) / np.float32(self.head_dim**0.5)
        if len(x) > 1:
            scores[:, np.arange(end) > np.arange(start, end)[:, None]] = -np.inf
        weights = softmax(scores)
        return o_proj((weights @ v).transpose(1, 0, 2).reshape(len(x), self.dim)), weights

    def mlp(self, x, layer):
        *_, fc1, fc2 = self.layers[layer]
        return fc2(np.square(np.maximum(fc1(x), 0)))

    def hidden(self, ids, cache):
        x = self.embed(ids)
        for layer in range(self.n_layers):
            x = x + self.attention(norm(x), layer, cache)[0]
            x = x + self.mlp(norm(x), layer)
        cache.length += len(ids)
        return norm(x)

    def logits(self, ids, cache, last=1):
        """The logits after each of the `last` last tokens."""
        return 15 * np.tanh(self.head(self.hidden(ids, cache)[-last:]) / 15)


# ------------------------------------------------------------------ generating


def best(text, logits):
    return int(logits.argmax())


def generate(model, cache, prompt, count, stop, choose=best):
    """Yields up to count tokens, and stops at a stop token. choose() gets the text so far and the logits."""
    text, ids = list(prompt), prompt
    for _ in range(count):
        if cache.length + len(ids) > model.context:
            return
        token = choose(text, model.logits(ids, cache)[0])
        if token in stop:
            return
        yield token
        text.append(token)
        ids = [token]


def probabilities(logits, temperature, top_k=0):
    logits = logits.astype(np.float64) / temperature
    if 0 < top_k < logits.shape[-1]:
        limit = np.partition(logits, -top_k, axis=-1)[..., -top_k, None]
        logits = np.where(logits < limit, -np.inf, logits)
    return softmax(logits)


def pick(p):
    return int(np.searchsorted(np.cumsum(p), random.random() * p.sum(), side="right").clip(0, len(p) - 1))


def speculate(model, draft, prompt, k, count, stop):
    """Returns (tokens, passes through the big model after the first one)."""
    cache, draft_cache = Cache(model), Cache(draft)
    out = [int(model.logits(prompt, cache)[0].argmax())]
    passes = 0
    while len(out) < count and out[-1] not in stop:
        text = prompt + out
        guesses = []
        for _ in range(min(k, count - len(out) - 1)):
            guesses.append(int(draft.logits((text + guesses)[draft_cache.length :], draft_cache)[0].argmax()))
        # The big model hasn't seen the last token yet.
        answers = model.logits([out[-1]] + guesses, cache, last=len(guesses) + 1).argmax(axis=1).tolist()
        passes += 1
        right = 0
        while right < len(guesses) and guesses[right] == answers[right]:
            right += 1
        for token in answers[: right + 1]:
            out.append(token)
            if token in stop:
                break
        cache.length = len(text) + right
        draft_cache.length = min(draft_cache.length, cache.length)
    if out[-1] in stop:
        out.pop()
    return out, passes


def speculative_sample(model, draft, prompt, k, count, state):
    """One random continuation. state: the caches after the prompt, and the counters."""
    cache, draft_cache, first_p, first_q = state["cache"], state["draft_cache"], state["p"], state["q"]
    cache.length = draft_cache.length = len(prompt)
    out, p, q = [], first_p, first_q
    while len(out) < count:
        guesses, qs = [], []
        for i in range(min(k, count - len(out))):
            qs.append(q)
            guesses.append(pick(q))
            q = probabilities(draft.logits([guesses[-1]], draft_cache)[0], 1.0)
        ps = [p, *probabilities(model.logits(guesses, cache, last=len(guesses)), 1.0)]
        right = 0
        while right < len(guesses):
            state["tried"] += 1
            token = guesses[right]
            if random.random() * qs[right][token] >= ps[right][token]:
                break
            state["accepted"] += 1
            right += 1
        out += guesses[:right]
        if len(out) == count:
            break
        if right < len(guesses):
            token = pick(np.maximum(ps[right] - qs[right], 0))
        else:
            token = pick(ps[right])
        out.append(token)
        cache.length = draft_cache.length = len(prompt) + len(out) - 1
        p = probabilities(model.logits([token], cache)[0], 1.0)
        q = probabilities(draft.logits([token], draft_cache)[0], 1.0)
    return out


# ------------------------------------------------------------------ watermarks


def mix(x):
    """Scrambles 64-bit integers. np.uint64 drops the bits that don't fit."""
    with np.errstate(over="ignore"):
        x = x + np.uint64(0x9E3779B97F4A7C15)
        x = (x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        x = (x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        return x ^ (x >> np.uint64(31))


def secret(key, previous, tokens):
    """A number from 0 up to 1 for each of the tokens."""
    with np.errstate(over="ignore"):
        h = mix(np.uint64(key))
        for token in previous:
            h = mix(h + np.uint64(token))
        return (mix(h + np.array(tokens, dtype=np.uint64)) >> np.uint64(11)) / 2.0**53


def is_green(u):
    return u < 0.5


def green_choice(key, bonus):
    def choose(text, logits):
        u = secret(key, text[-1:], np.arange(len(logits)))
        return int((logits + bonus * is_green(u)).argmax())

    return choose


def invisible_choice(key, temperature, top_k):
    def choose(text, logits):
        p = probabilities(logits, temperature, top_k)
        allowed = np.flatnonzero(p)
        # The logarithm of u ** (1 / p), which is in the same order.
        scores = np.log(secret(key, text[-4:], allowed)) / p[allowed]
        return int(allowed[scores.argmax()])

    return choose


def secrets_of_text(key, ids, before):
    """The secret number of every token, without repetitions."""
    groups = {tuple(ids[i - before : i + 1]) for i in range(before, len(ids))}
    return np.array([secret(key, group[:-1], group[-1:])[0] for group in sorted(groups)])


# -------------------------------------------------------------------- the chat


def calculate(expression):
    """+, -, *, / and parentheses. Returns None if it isn't valid."""
    tokens = re.findall(r"\d+\.?\d*|\.\d+|\S", expression.replace(",", ""))
    position = 0

    def peek():
        return tokens[position] if position < len(tokens) else ""

    def take():
        nonlocal position
        position += 1
        return tokens[position - 1]

    def total():
        value = product()
        while peek() in ("+", "-"):
            value = value + product() if take() == "+" else value - product()
        return value

    def product():
        value = factor()
        while peek() in ("*", "/"):
            value = value * factor() if take() == "*" else value / factor()
        return value

    def factor():
        if peek() == "-":
            take()
            return -factor()
        if peek() == "(":
            take()
            value = total()
            if peek() != ")":
                raise ValueError("expected )")
            take()
            return value
        return float(take())

    try:
        value = total()
        if position < len(tokens):
            return None
    except (ValueError, IndexError, ZeroDivisionError):
        return None
    return f"{value:.10g}" if abs(value) < 1e10 else str(int(value))


def reply(model, tokenizer, cache, ids, count):
    """Generates one reply. Tokens after a calculation are the result, not what the model says."""
    s = tokenizer.special
    forced, expression = [], None
    for _ in range(count):
        if cache.length + len(ids) > model.context:
            return
        token = int(model.logits(ids, cache)[0].argmax())
        if forced:
            token = forced.pop(0)
        if token in tokenizer.stop:
            return
        yield token
        ids = [token]
        if token == s["<|python_start|>"]:
            expression = []
        elif token == s["<|python_end|>"] and expression is not None:
            result = calculate(tokenizer.decode(expression).decode("utf-8", "replace"))
            if result is not None:
                forced = [s["<|output_start|>"], *tokenizer.encode(result), s["<|output_end|>"]]
            expression = None
        elif expression is not None:
            expression.append(token)


def write(data):
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def chat(directory, count, gpu):
    model, tokenizer = Model(directory, gpu), Tokenizer(directory)
    s, cache = tokenizer.special, Cache(model)
    text = [s["<|bos|>"]]
    for line in sys.stdin:
        text += [s["<|user_start|>"], *tokenizer.encode(line.rstrip("\n")), s["<|user_end|>"], s["<|assistant_start|>"]]
        # The cache may be missing the end of the last reply too.
        for token in reply(model, tokenizer, cache, text[cache.length :], count):
            write(tokenizer.decode([token]))
            text.append(token)
        write(b"\n")
        text.append(s["<|assistant_end|>"])


# ---------------------------------------------------------------- quantization


def quantize(source, target):
    weights, tensors = Weights(source), {}
    for name in weights.header:
        w = weights.tensor(name)
        scale = np.abs(w).max(axis=1) / 127
        scale[scale == 0] = 1
        tensors[name] = ("I8", np.rint(w / scale[:, None]).astype(np.int8))
        tensors[name.replace(".weight", ".scale")] = ("F32", scale)
    os.makedirs(target, exist_ok=True)
    for name in ("config.json", "tokenizer.txt", "special_tokens.json"):
        shutil.copy(os.path.join(source, name), target)
    header, position = {}, 0
    for name, (kind, x) in tensors.items():
        header[name] = {"dtype": kind, "shape": x.shape, "data_offsets": [position, position + x.nbytes]}
        position += x.nbytes
    header = json.dumps(header).encode()
    with open(os.path.join(target, "model.safetensors"), "wb") as f:
        f.write(struct.pack("<Q", len(header)) + header)
        for _, x in tensors.values():
            f.write(x.tobytes())


# ----------------------------------------------------------------- the commands


def print_rows(x):
    for row in x:
        print(" ".join(f"{v:.4f}" for v in row))


def numbers(words):
    return [int(w) for w in words]


def main():
    args = [a for a in sys.argv[1:] if a != "--gpu"]
    gpu = len(args) < len(sys.argv) - 1
    command, directory, *args = args

    if command == "tensors":
        for name, info in sorted(Weights(directory).header.items()):
            print(name, info["dtype"], "x".join(map(str, info["shape"])))
    elif command == "row":
        print(" ".join(f"{v:.6f}" for v in Weights(directory).tensor(args[0])[int(args[1])]))
    elif command == "decode":
        write(Tokenizer(directory).decode(numbers(args)) + b"\n")
    elif command == "merge":
        print(*Tokenizer(directory).merge(args[0].encode()))
    elif command == "encode":
        print(*Tokenizer(directory).encode(args[0]))
    elif command == "train-tokenizer":
        with open(directory, encoding="utf-8", newline="") as f:
            text = f.read()
        for i, pair in enumerate(train_tokenizer(text, int(args[0]))):
            print(256 + i, *pair)
    elif command == "quantize":
        quantize(directory, args[0])
    elif command == "chat":
        chat(directory, int(args[0]), gpu)
    elif command == "attention-weights":
        model, ids = Model(directory), numbers(args[1:])
        print_rows(model.attention(norm(model.embed(ids)), 0, Cache(model))[1][int(args[0])])
    elif command in ("embed", "query-heads", "queries", "attention", "mlp", "hidden"):
        model, ids = Model(directory), numbers(args)
        x = model.embed(ids)
        if command == "query-heads":
            x = norm(model.query_heads(norm(x), 0)).reshape(len(ids), -1)
        elif command == "queries":
            x = model.queries(norm(x), 0).reshape(len(ids), -1)
        elif command == "attention":
            x = model.attention(norm(x), 0, Cache(model))[0]
        elif command == "mlp":
            x = model.mlp(norm(x), 0)
        elif command == "hidden":
            x = model.hidden(ids, Cache(model))
        print_rows(x)
    elif command == "next":
        model = Model(directory)
        logits = model.logits(numbers(args), Cache(model))[0]
        p = softmax(logits)
        for i in np.argsort(-logits)[:5]:
            print(f"{i} {logits[i]:.4f} {p[i]:.4f}")
    elif command == "sample":
        model = Model(directory)
        p = probabilities(model.logits(numbers(args[3:]), Cache(model))[0], float(args[0]), int(args[1]))
        for _ in range(int(args[2])):
            print(pick(p))
    elif command == "generate":
        model, tokenizer = Model(directory, gpu), Tokenizer(directory)
        prompt = [tokenizer.special["<|bos|>"], *tokenizer.encode(args[1])]
        for token in generate(model, Cache(model), prompt, int(args[0]), tokenizer.stop):
            write(tokenizer.decode([token]))
        write(b"\n")
    elif command == "secret":
        for u in secret(int(directory), numbers(args[0].split(",")), numbers(args[1:])):
            print(f"{u:.6f}", "green" if is_green(u) else "red")
    elif command in ("watermark", "invisible"):
        model, tokenizer = Model(directory, gpu), Tokenizer(directory)
        *options, count, text = args
        if command == "watermark":
            choose = green_choice(int(options[0]), float(options[1]))
        else:
            choose = invisible_choice(int(options[0]), float(options[1]), int(options[2]))
        prompt = [tokenizer.special["<|bos|>"], *tokenizer.encode(text)]
        for token in generate(model, Cache(model), prompt, int(count), tokenizer.stop, choose):
            write(tokenizer.decode([token]))
        write(b"\n")
    elif command == "detect":
        u = secrets_of_text(int(args[0]), Tokenizer(directory).encode(args[1]), 1)
        n, green = len(u), int(is_green(u).sum())
        print(f"green: {green} of {n}\nz: {(green - n / 2) / (n**0.5 / 2):.2f}")
    elif command == "detect-invisible":
        u = secrets_of_text(int(args[0]), Tokenizer(directory).encode(args[1]), 4)
        n, points = len(u), -np.log(1 - u).sum()
        print(f"tokens: {n}\npoints: {points:.2f}\nz: {(points - n) / n**0.5:.2f}")
    elif command == "loss":
        model, tokenizer = Model(directory), Tokenizer(directory)
        ids = [tokenizer.special["<|bos|>"], *tokenizer.encode(args[0])]
        p = softmax(model.logits(ids, Cache(model), last=len(ids)).astype(np.float64))
        print(f"loss: {-np.log(p[np.arange(len(ids) - 1), ids[1:]]).mean():.4f}")
    elif command == "check":
        model = Model(directory)
        prompt, guesses = (numbers(a.split(",")) for a in args)
        answers = model.logits(prompt + guesses, Cache(model), last=len(guesses) + 1).argmax(axis=1).tolist()
        right = 0
        while right < len(guesses) and guesses[right] == answers[right]:
            right += 1
        print(f"accepted: {right}\nnext: {answers[right]}")
    elif command == "speculate":
        model, draft, tokenizer = Model(directory), Model(args[0]), Tokenizer(directory)
        prompt = [tokenizer.special["<|bos|>"], *tokenizer.encode(args[3])]
        out, passes = speculate(model, draft, prompt, int(args[1]), int(args[2]), tokenizer.stop)
        write(tokenizer.decode(out) + b"\n")
        print(f"passes: {passes}")
    elif command == "speculative-sample":
        model, draft = Model(directory), Model(args[0])
        k, runs, count, *prompt = numbers(args[1:])
        state = {"cache": Cache(model), "draft_cache": Cache(draft), "accepted": 0, "tried": 0}
        state["p"] = probabilities(model.logits(prompt, state["cache"])[0], 1.0)
        state["q"] = probabilities(draft.logits(prompt, state["draft_cache"])[0], 1.0)
        for _ in range(runs):
            print(*speculative_sample(model, draft, prompt, k, count, state))
        print(f"accepted: {state['accepted']} of {state['tried']}")


if __name__ == "__main__":
    main()
