"""Generates FAST templates and encodes messages, recording the expected output.

The encoder follows the subset of FAST 1.1 described in the stage instructions:

- integers (uInt32, int32, uInt64, int64), ASCII strings and decimals
- optional fields use the nullable encodings
- operators: constant, default, copy, increment, delta (operators are never
  used on decimals; increment and delta only on integers)
- one global dictionary keyed by field name, reset at the start of every packet
- the template identifier uses the copy operator (first presence map bit)
- sequences with a mandatory uInt32 length and no operator on the length
"""

from dataclasses import dataclass, field
from typing import Optional

INT_KINDS = ("uInt32", "int32", "uInt64", "int64")
ALL_KINDS = INT_KINDS + ("string", "decimal")

# (name, FIX tag, kind). Message-level fields and sequence entry fields are disjoint.
MESSAGE_POOL = [
    ("SendingTime", 52, "uInt64"),
    ("TradeDate", 75, "uInt32"),
    ("Symbol", 55, "string"),
    ("SecurityExchange", 207, "string"),
    ("TradingSessionID", 336, "string"),
    ("TickDirection", 274, "int32"),
    ("TotalVolumeTraded", 387, "uInt64"),
    ("OpenInterestChange", 5792, "int64"),
    ("HighPx", 332, "decimal"),
    ("LowPx", 333, "decimal"),
    ("NetChgPrevDay", 451, "decimal"),
    ("MarketDepth", 264, "uInt32"),
    ("SettlDate", 64, "uInt32"),
    ("SecurityGroup", 1151, "string"),
    ("TradingSessionSubID", 625, "string"),
    ("ApplVerID", 1128, "string"),
    ("MaturityMonthYear", 200, "uInt32"),
    ("PriorityIndicator", 5800, "int32"),
]
ENTRY_POOL = [
    ("MDUpdateAction", 279, "uInt32"),
    ("MDEntryType", 269, "string"),
    ("SecurityID", 48, "uInt32"),
    ("RptSeq", 83, "uInt32"),
    ("MDPriceLevel", 1023, "uInt32"),
    ("NumberOfOrders", 346, "int32"),
    ("MDEntrySize", 271, "int64"),
    ("QuoteCondition", 276, "string"),
    ("MDEntryPx", 270, "decimal"),
]
SYMBOLS = ["ESZ5", "NQH6", "6EZ5", "CLF6", "GCG6", "ZNH6", "YMZ5", "RTYZ5"]
SHORT_STRINGS = ["0", "1", "2", "J", "K", "XCME", "XNYM", "2", "C", ""]

# Operators that need a presence map bit (constant only when optional).
def uses_pmap_bit(f) -> bool:
    return f.op in ("default", "copy", "increment") or (f.op == "constant" and f.optional)


@dataclass
class Features:
    kinds: tuple = ("uInt32", "int32", "uInt64", "int64", "string")
    optional: bool = False
    ops: tuple = ()  # operators besides "none"
    multi: bool = False  # several messages per packet
    sequences: bool = False
    seq_pmap: bool = False  # operators needing pmap bits inside sequences


@dataclass
class Field:
    name: str
    id: int
    kind: str
    optional: bool = False
    op: str = "none"
    op_value: Optional[object] = None  # typed initial/default/constant value

    def xml(self, rng, indent):
        attrs = [f'name="{self.name}"', f'id="{self.id}"']
        rng.shuffle(attrs)
        if self.optional:
            attrs.append('presence="optional"')
        elif rng.random() < 0.15:
            attrs.append('presence="mandatory"')
        open_tag = f"{indent}<{self.kind} {' '.join(attrs)}"
        if self.op == "none":
            return [open_tag + "/>"]
        value = "" if self.op_value is None else f' value="{self.op_value}"'
        return [open_tag + ">", f"{indent}  <{self.op}{value}/>", f"{indent}</{self.kind}>"]


@dataclass
class Sequence:
    name: str
    length_name: str
    length_id: int
    fields: list

    def xml(self, rng, indent):
        lines = [f'{indent}<sequence name="{self.name}">', f'{indent}  <length name="{self.length_name}" id="{self.length_id}"/>']
        for f in self.fields:
            lines += f.xml(rng, indent + "  ")
        return lines + [f"{indent}</sequence>"]


@dataclass
class Template:
    id: int
    name: str
    instructions: list = field(default_factory=list)

    def xml(self, rng):
        attrs = [f'name="{self.name}"', f'id="{self.id}"']
        rng.shuffle(attrs)
        lines = [f"  <template {' '.join(attrs)}>"]
        for ins in self.instructions:
            lines += ins.xml(rng, "    ")
        return lines + ["  </template>"]

    def summary(self):
        lines = [f"template {self.id} {self.name}"]
        for f in self.instructions:
            lines.append(f"  {f.kind} {f.name} id={f.id}" + (" optional" if f.optional else ""))
        return lines


def render_xml(templates, rng) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<templates xmlns="http://www.fixprotocol.org/ns/fast/td/1.1">']
    for t in templates:
        lines += t.xml(rng)
    lines.append("</templates>")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- values


def fresh_value(kind, rng, small=False):
    if kind == "string":
        return rng.choice(SYMBOLS + SHORT_STRINGS)
    if kind == "decimal":
        mantissa = rng.choice([
            0,
            rng.randint(-999, 999),
            rng.randint(-10**9, 10**9),
            rng.randint(-99_999, 99_999) * rng.choice([10, 100, 1000]),  # trailing zeros, e.g. prices
        ])
        return (rng.randint(-6, 2), mantissa)
    if small:
        return rng.randint(0, 10**6)
    bits = {"uInt32": 32, "int32": 31, "uInt64": 63, "int64": 62}[kind]
    magnitude = rng.choice([rng.randint(0, 63), rng.randint(64, 8191), rng.randint(0, 2**bits - 1)])
    if kind.startswith("int") and rng.random() < 0.5:
        magnitude = -magnitude - (1 if kind == "int32" and magnitude == 2**31 - 1 else 0)
    return magnitude


def format_decimal(exponent, mantissa) -> str:
    if mantissa == 0:
        return "0"
    sign = "-" if mantissa < 0 else ""
    digits = str(abs(mantissa))
    if exponent >= 0:
        return sign + digits + "0" * exponent
    digits = digits.rjust(-exponent + 1, "0")
    integer, fraction = digits[:exponent], digits[exponent:].rstrip("0")
    return sign + integer + ("." + fraction if fraction else "")


def format_value(kind, value) -> str:
    if kind == "decimal":
        return format_decimal(*value)
    return str(value)


# ---------------------------------------------------------------- templates


def make_field(rng, features: Features, name, fid, kind, in_sequence=False, mandatory=False):
    f = Field(name, fid, kind)
    f.optional = features.optional and not mandatory and rng.random() < 0.35
    ops = [op for op in features.ops if not (kind == "decimal" or (op in ("increment", "delta") and kind not in INT_KINDS))]
    if in_sequence and not features.seq_pmap:
        ops = [op for op in ops if op in ("delta", "constant")]
    if ops and rng.random() < 0.8:
        f.op = rng.choice(ops)
    if in_sequence and not features.seq_pmap and f.op == "constant":
        f.optional = False
    if f.op == "constant":
        f.op_value = fresh_value(kind, rng, small=True)
    elif f.op == "default":
        if not f.optional or rng.random() < 0.6:
            f.op_value = fresh_value(kind, rng, small=True)
    elif f.op in ("copy", "increment", "delta") and rng.random() < 0.4:
        f.op_value = fresh_value(kind, rng, small=True)
    return f


def make_templates(rng, features: Features):
    """Returns templates; field names map to one definition across all templates
    so that the shared dictionary is used consistently."""
    pool = [p for p in MESSAGE_POOL + ([] if features.sequences else ENTRY_POOL) if p[2] in features.kinds]
    entry_pool = [p for p in ENTRY_POOL if p[2] in features.kinds]
    defs, entry_defs = {}, {}
    for name, fid, kind in pool:
        defs[name] = make_field(rng, features, name, fid, kind)
    for name, fid, kind in entry_pool:
        entry_defs[name] = make_field(rng, features, name, fid, kind, in_sequence=True)

    seq_ops = [op for op in features.ops if op in ("increment", "copy", "delta")]
    msg_seq_num = Field("MsgSeqNum", 34, "uInt32")
    if seq_ops and rng.random() < 0.8:
        msg_seq_num.op = "increment" if "increment" in seq_ops else rng.choice(seq_ops)

    names = ["MDIncRefresh", "SecurityStatus", "SnapshotFullRefresh", "QuoteRequest", "News", "TradeSummary"]
    rng.shuffle(names)
    ids = rng.sample(range(1, 400), 3)
    templates = []
    for i in range(rng.randint(2, 3)):
        t = Template(ids[i], names[i])
        t.instructions.append(msg_seq_num)
        # With operators, use enough fields that presence maps span several
        # bytes, so truncated presence maps (trailing zero bits dropped) occur.
        count = (len(defs) if i == 0 else rng.randint(4, 10)) if features.ops else rng.randint(2, 6)
        chosen = rng.sample(sorted(defs), min(len(defs), count))
        t.instructions += [defs[n] for n in chosen]
        if features.sequences and entry_defs and rng.random() < 0.75:
            entries = rng.sample(sorted(entry_defs), min(len(entry_defs), rng.randint(2, 5)))
            t.instructions.append(Sequence("MDEntries", "NoMDEntries", 268, [entry_defs[n] for n in entries]))
        templates.append(t)
    if features.sequences and not any(isinstance(i, Sequence) for t in templates for i in t.instructions):
        entries = rng.sample(sorted(entry_defs), min(len(entry_defs), 3))
        templates[0].instructions.append(Sequence("MDEntries", "NoMDEntries", 268, [entry_defs[n] for n in entries]))
    return templates


# ---------------------------------------------------------------- encoding

UNDEF = object()  # dictionary entry never assigned


def enc_uint(v: int) -> bytes:
    groups = [v & 0x7F]
    v >>= 7
    while v:
        groups.append(v & 0x7F)
        v >>= 7
    groups.reverse()
    groups[-1] |= 0x80
    return bytes(groups)


def enc_int(v: int) -> bytes:
    groups = []
    while True:
        groups.append(v & 0x7F)
        v >>= 7
        if (v == 0 and not groups[-1] & 0x40) or (v == -1 and groups[-1] & 0x40):
            break
    groups.reverse()
    groups[-1] |= 0x80
    return bytes(groups)


def enc_ascii(s: Optional[str], optional: bool) -> bytes:
    if s is None:
        return b"\x80"
    if s == "":
        return b"\x00\x80" if optional else b"\x80"
    raw = s.encode("ascii")
    return raw[:-1] + bytes([raw[-1] | 0x80])


def enc_value(kind, value, optional) -> bytes:
    if kind == "string":
        return enc_ascii(value, optional)
    if kind == "decimal":
        if value is None:
            return b"\x80"
        exponent, mantissa = value
        return enc_value("int32", exponent, optional) + enc_int(mantissa)
    if value is None:
        return b"\x80"
    if kind.startswith("u"):
        return enc_uint(value + 1 if optional else value)
    return enc_int(value + 1 if optional and value >= 0 else value)


def enc_pmap(bits) -> bytes:
    bits = list(bits) or [0]
    while len(bits) % 7:
        bits.append(0)
    groups = [int("".join(map(str, bits[i:i + 7])), 2) for i in range(0, len(bits), 7)]
    while len(groups) > 1 and groups[-1] == 0:  # trailing zero bits may be omitted
        groups.pop()
    groups[-1] |= 0x80
    return bytes(groups)


def pmap_string(pmap: bytes) -> str:
    return "".join(format(b & 0x7F, "07b") for b in pmap)


class Encoder:
    """Encodes messages for one packet (the dictionary is per packet)."""

    def __init__(self, rng):
        self.rng = rng
        self.dict = {}
        self.prev_tid = None

    def choose(self, f: Field):
        rng, prev = self.rng, self.dict.get(f.name, UNDEF)
        assigned = prev is not UNDEF and prev is not None
        if f.op == "constant":
            return f.op_value if not f.optional or rng.random() < 0.6 else None
        if f.optional and rng.random() < 0.2:
            return None
        if f.op == "default" and rng.random() < 0.5 and (f.op_value is not None or f.optional):
            return f.op_value
        if f.op == "copy":
            if assigned and rng.random() < 0.65:
                return prev
            if prev is UNDEF and f.op_value is not None and rng.random() < 0.5:
                return f.op_value
        if f.op == "increment":
            if assigned and rng.random() < 0.7:
                return prev + 1
            if prev is UNDEF and f.op_value is not None and rng.random() < 0.5:
                return f.op_value
            return fresh_value(f.kind, rng, small=True)
        if f.op == "delta":
            base = prev if assigned else (f.op_value if f.op_value is not None else 0)
            if rng.random() < 0.7:
                value = base + rng.randint(-300, 300)
                return max(value, 0) if f.kind.startswith("u") else value
            return fresh_value(f.kind, rng, small=True)
        return fresh_value(f.kind, rng)

    def field(self, f: Field, bits, body, out):
        v = self.choose(f)
        prev = self.dict.get(f.name, UNDEF)
        if f.op == "none":
            body += enc_value(f.kind, v, f.optional)
        elif f.op == "constant":
            if f.optional:
                bits.append(0 if v is None else 1)
        elif f.op == "default":
            if v == f.op_value:
                bits.append(0)
            else:
                bits.append(1)
                body += enc_value(f.kind, v, f.optional)
        elif f.op in ("copy", "increment"):
            if prev is UNDEF:
                implied = f.op_value if (f.op_value is not None or f.optional) else UNDEF
            elif prev is None:
                implied = None
            else:
                implied = prev if f.op == "copy" else prev + 1
            if implied is not UNDEF and v == implied:
                bits.append(0)
            else:
                bits.append(1)
                body += enc_value(f.kind, v, f.optional)
            self.dict[f.name] = v
        elif f.op == "delta":
            if v is None:
                body += b"\x80"
            else:
                base = prev if prev not in (UNDEF, None) else (f.op_value if f.op_value is not None else 0)
                body += enc_value("int64", v - base, f.optional)
                self.dict[f.name] = v
        if v is not None:
            out.append((f.id, format_value(f.kind, v)))

    def message(self, t: Template):
        bits, body, out = [], bytearray(), []
        if t.id == self.prev_tid:
            bits.append(0)
        else:
            bits.append(1)
            body += enc_uint(t.id)
        self.prev_tid = t.id
        for ins in t.instructions:
            if isinstance(ins, Field):
                self.field(ins, bits, body, out)
                continue
            count = self.rng.choice([0, 1, 1, 2, 2, 3, 4])
            body += enc_uint(count)
            out.append((ins.length_id, str(count)))
            needs_pmap = any(uses_pmap_bit(f) for f in ins.fields)
            for _ in range(count):
                entry_bits, entry_body = [], bytearray()
                for f in ins.fields:
                    self.field(f, entry_bits, entry_body, out)
                if needs_pmap:
                    body += enc_pmap(entry_bits)
                body += entry_body
        pmap = enc_pmap(bits)
        return pmap + bytes(body), pmap, out
