"""The reference nanochat model, in NumPy with 64-bit floats.

It follows karpathy/nanochat as released in October 2025, and reads the files
of nanochat-students/nanochat-d20 on Hugging Face. It also makes the small
models that the tester runs the player's program with.

tokens.txt has the first 4096 tokens of nanochat-d20 (Apache License 2.0).
"""

import json
import math
import os
import struct

import numpy as np

SPECIAL = ["<|bos|>", "<|user_start|>", "<|user_end|>", "<|assistant_start|>", "<|assistant_end|>",
           "<|python_start|>", "<|python_end|>", "<|output_start|>", "<|output_end|>"]


# ------------------------------------------------------------------ safetensors

def bf16_to_f32(raw):
    return (np.frombuffer(raw, "<u2").astype("<u4") << 16).view("<f4")


def f32_to_bf16(array):
    """Cuts off the low half. That's exact for values made by `round_bf16`."""
    return (np.ascontiguousarray(array, "<f4").view("<u4") >> 16).astype("<u2").tobytes()


def round_bf16(array):
    bits = np.ascontiguousarray(array, "<f4").view("<u4")
    return ((bits + 0x7FFF + ((bits >> 16) & 1)) & 0xFFFF0000).view("<f4")


def write_safetensors(path, tensors, shuffle=None):
    """tensors: name -> (dtype, shape, bytes). The data can be in another order than the header."""
    names = list(tensors)
    order = list(names)
    if shuffle:
        shuffle.shuffle(order)
    offsets, position = {}, 0
    for name in order:
        offsets[name] = [position, position + len(tensors[name][2])]
        position += len(tensors[name][2])
    header = {"__metadata__": {"format": "pt"}}
    header.update({n: {"dtype": tensors[n][0], "shape": list(tensors[n][1]), "data_offsets": offsets[n]} for n in names})
    raw = json.dumps(header, separators=(",", ":")).encode()
    raw += b" " * (-len(raw) % 8)
    with open(path, "wb") as f:
        f.write(struct.pack("<Q", len(raw)) + raw)
        for name in order:
            f.write(tensors[name][2])


def read_safetensors(path):
    """name -> (dtype, shape, memoryview)"""
    data = memoryview(np.memmap(path, mode="r"))
    size = struct.unpack("<Q", data[:8])[0]
    header = json.loads(bytes(data[8:8 + size]))
    header.pop("__metadata__", None)
    base = 8 + size
    return {n: (t["dtype"], tuple(t["shape"]), data[base + t["data_offsets"][0]:base + t["data_offsets"][1]])
            for n, t in header.items()}


def to_array(dtype, shape, raw):
    if dtype == "BF16":
        flat = bf16_to_f32(raw)
    else:
        flat = np.frombuffer(raw, {"F32": "<f4", "I8": "i1"}[dtype])
    return flat.reshape(shape)


# -------------------------------------------------------------------- the model

class Config:
    def __init__(self, dim, layers, heads, kv_heads, vocab, context=2048, theta=10000.0):
        self.dim, self.layers, self.heads, self.kv_heads = dim, layers, heads, kv_heads
        self.vocab, self.context, self.theta = vocab, context, theta
        self.head_dim = dim // heads

    def to_json(self):
        return {"model_type": "nanochat", "hidden_size": self.dim, "intermediate_size": 4 * self.dim,
                "num_hidden_layers": self.layers, "num_attention_heads": self.heads, "num_key_value_heads": self.kv_heads,
                "vocab_size": self.vocab, "max_position_embeddings": self.context, "rope_theta": self.theta,
                "logits_soft_cap": 15.0, "hidden_act": "relu2"}

    @staticmethod
    def from_json(c):
        return Config(c["hidden_size"], c["num_hidden_layers"], c["num_attention_heads"], c["num_key_value_heads"],
                      c["vocab_size"], c["max_position_embeddings"], c["rope_theta"])


def norm(x):
    return x / np.sqrt(np.mean(x * x, axis=-1, keepdims=True) + 1e-6)


def softmax(x):
    e = np.exp(x - x.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


class Cache:
    def __init__(self, layers):
        self.k, self.v, self.length = [None] * layers, [None] * layers, 0

    def truncate(self, length):
        self.k = [k[:length] for k in self.k]
        self.v = [v[:length] for v in self.v]
        self.length = length


class Model:
    def __init__(self, config, weights, dtype=np.float64):
        self.config, self.dtype = config, dtype
        w = {n: a.astype(dtype) for n, a in weights.items()}
        self.embed, self.head = w["model.embed_tokens.weight"], w["lm_head.weight"]
        self.layers = [{k: w[f"model.layers.{i}.{k}.weight"] for k in
                        ("self_attn.q_proj", "self_attn.k_proj", "self_attn.v_proj", "self_attn.o_proj", "mlp.fc1", "mlp.fc2")}
                       for i in range(config.layers)]

    @staticmethod
    def load(directory, dtype=np.float64):
        with open(os.path.join(directory, "config.json")) as f:
            config = Config.from_json(json.load(f))
        raw = read_safetensors(os.path.join(directory, "model.safetensors"))
        return Model(config, {n: to_array(*t) for n, t in raw.items()}, dtype)

    def rotate(self, x, start=0):
        """x: (positions, heads, head_dim)"""
        half = x.shape[2] // 2
        angle = np.outer(np.arange(start, start + len(x)), self.config.theta ** (-np.arange(half) / half))[:, None, :]
        cos, sin = np.cos(angle).astype(self.dtype), np.sin(angle).astype(self.dtype)
        a, b = x[..., :half], x[..., half:]
        return np.concatenate([a * cos + b * sin, b * cos - a * sin], axis=2)

    def embedded(self, ids):
        return norm(self.embed[np.asarray(ids, dtype=int)])

    def queries(self, x, layer=0, start=0):
        c = self.config
        return norm(self.rotate((x @ self.layers[layer]["self_attn.q_proj"].T).reshape(len(x), c.heads, c.head_dim), start))

    def attention(self, x, layer, cache=None):
        """Returns (output, attention weights as [head, query, key]). x is already normalized."""
        c, w, start = self.config, self.layers[layer], cache.length if cache else 0
        q = self.queries(x, layer, start)
        k = norm(self.rotate((x @ w["self_attn.k_proj"].T).reshape(len(x), c.kv_heads, c.head_dim), start))
        v = (x @ w["self_attn.v_proj"].T).reshape(len(x), c.kv_heads, c.head_dim)
        if cache:
            if cache.k[layer] is not None:
                k, v = np.concatenate([cache.k[layer], k]), np.concatenate([cache.v[layer], v])
            cache.k[layer], cache.v[layer] = k, v
        share = c.heads // c.kv_heads
        k, v = np.repeat(k, share, axis=1), np.repeat(v, share, axis=1)
        scores = np.einsum("qhd,khd->hqk", q, k, optimize=True) / math.sqrt(c.head_dim)
        future = np.arange(len(k))[None, :] > start + np.arange(len(x))[:, None]
        weights = softmax(np.where(future, -np.inf, scores))
        out = np.einsum("hqk,khd->qhd", weights, v, optimize=True).reshape(len(x), c.dim)
        return out @ w["self_attn.o_proj"].T, weights

    def mlp(self, x, layer):
        w = self.layers[layer]
        return np.square(np.maximum(x @ w["mlp.fc1"].T, 0)) @ w["mlp.fc2"].T

    def hidden(self, ids, cache=None):
        x = self.embedded(ids)
        for i in range(self.config.layers):
            x = x + self.attention(norm(x), i, cache)[0]
            x = x + self.mlp(norm(x), i)
        if cache:
            cache.length += len(ids)
        return norm(x)

    def logits(self, ids, cache=None, last=True):
        h = self.hidden(ids, cache)
        y = (h[-1:] if last else h) @ self.head.T
        y = 15 * np.tanh(y / 15)
        return y[0] if last else y

    def greedy(self, prompt, max_tokens, stop):
        """Returns (tokens, smallest gap between the best and the second best logit)."""
        cache, out, gap, ids = Cache(self.config.layers), [], math.inf, list(prompt)
        while len(out) < max_tokens and len(prompt) + len(out) < self.config.context:
            y = self.logits(ids, cache)
            second, best = np.partition(y, -2)[-2:]
            gap = min(gap, best - second)
            token = int(y.argmax())
            if token in stop:
                break
            out.append(token)
            ids = [token]
        return out, gap


# ------------------------------------------------------------------ watermarks

def mix(x):
    x = (x + 0x9E3779B97F4A7C15) % 2**64
    x = (x ^ x >> 30) * 0xBF58476D1CE4E5B9 % 2**64
    x = (x ^ x >> 27) * 0x94D049BB133111EB % 2**64
    return x ^ x >> 31


def secret(key, previous, token):
    h = mix(key)
    for t in (*previous, token):
        h = mix((h + t) % 2**64)
    return (h >> 11) / 2**53


def text_secrets(key, ids, before, repeats=False):
    """The secret number of every token with `before` tokens in front of it. Repetitions count once."""
    groups = [tuple(ids[i - before:i + 1]) for i in range(before, len(ids))]
    return np.array([secret(key, g[:-1], g[-1]) for g in (groups if repeats else dict.fromkeys(groups))])


# ---------------------------------------------------------------- the tokenizer

import unicodedata  # noqa: E402


def is_letter(c):
    return unicodedata.category(c)[0] == "L"


def is_number(c):
    return unicodedata.category(c)[0] == "N"


def split(text):
    """The chunks of nanochat's split pattern (GPT-4's, with at most two digits)."""
    out, i, n = [], 0, len(text)
    while i < n:
        c, j = text[i], None
        if c == "'":
            for size in (1, 2):
                if text[i + 1:i + 1 + size].lower() in (("s", "d", "m", "t") if size == 1 else ("ll", "ve", "re")):
                    j = i + 1 + size
                    break
        if j is None:
            k = i if is_letter(c) or is_number(c) or c in "\r\n" else i + 1
            if k < n and is_letter(text[k]):
                j = k
                while j < n and is_letter(text[j]):
                    j += 1
        if j is None and is_number(c):
            j = i + 2 if i + 1 < n and is_number(text[i + 1]) else i + 1
        if j is None:
            k = i + (c == " ")
            other = lambda x: not (x.isspace() or is_letter(x) or is_number(x))  # noqa: E731
            if k < n and other(text[k]):
                j = k
                while j < n and other(text[j]):
                    j += 1
                while j < n and text[j] in "\r\n":
                    j += 1
        if j is None:
            j = i
            while j < n and text[j].isspace():
                j += 1
            newline = max(text.rfind("\n", i, j), text.rfind("\r", i, j))
            if newline >= 0:
                j = newline + 1
            elif j < n and j - i > 1:
                j -= 1
        out.append(text[i:j])
        i = j
    return out


class Tokenizer:
    def __init__(self, tokens):
        self.tokens = tokens  # id -> bytes, without the special tokens
        self.ids = {t: i for i, t in enumerate(tokens)}
        self.special = {name: len(tokens) + i for i, name in enumerate(SPECIAL)}
        self.stop = {self.special["<|assistant_end|>"], self.special["<|bos|>"]}
        self.vocab = len(tokens) + len(SPECIAL)

    @staticmethod
    def load(path, limit=None):
        with open(path) as f:
            tokens = [bytes.fromhex(line) for line in f.read().split("\n") if line]
        return Tokenizer(tokens[:limit])

    def save(self, directory):
        with open(os.path.join(directory, "tokenizer.txt"), "w") as f:
            f.write("".join(t.hex() + "\n" for t in self.tokens))
        with open(os.path.join(directory, "special_tokens.json"), "w") as f:
            json.dump(self.special, f, indent=2)

    def merge(self, chunk):
        """The token ids of one chunk of bytes."""
        parts = [bytes([b]) for b in chunk]
        while len(parts) > 1:
            ranks = [self.ids.get(a + b, math.inf) for a, b in zip(parts, parts[1:])]
            best = min(ranks)
            if best == math.inf:
                break
            i = ranks.index(best)
            parts[i:i + 2] = [parts[i] + parts[i + 1]]
        return [self.ids[p] for p in parts]

    def encode(self, text):
        return [i for chunk in split(text) for i in self.merge(chunk.encode())]

    def decode_bytes(self, ids):
        names = {i: n.encode() for n, i in self.special.items()}
        return b"".join(self.tokens[i] if i < len(self.tokens) else names[i] for i in ids)
