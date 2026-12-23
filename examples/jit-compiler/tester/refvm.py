"""Reference model of the bytecode, a random program generator and a shrinker."""

import operator

MASK = (1 << 64) - 1
MIN, MAX = -(1 << 63), (1 << 63) - 1
MAX_DEPTH = 10_000
DIV, OOB, OVERFLOW = "division by zero", "memory access out of bounds", "stack overflow"


def wrap(value):
    value &= MASK
    return value - (1 << 64) if value >> 63 else value


class Trap(Exception):
    pass


class TooLong(Exception):
    """The program ran for more steps than the caller allows."""


def _div(a, b):
    if b == 0:
        raise Trap(DIV)
    q = abs(a) // abs(b)
    return wrap(-q if (a < 0) != (b < 0) else q)


def _rem(a, b):
    if b == 0:
        raise Trap(DIV)
    r = abs(a) % abs(b)
    return -r if a < 0 else r


OPS = {
    "add": lambda a, b: wrap(a + b), "sub": lambda a, b: wrap(a - b), "mul": lambda a, b: wrap(a * b),
    "div": _div, "rem": _rem, "and": operator.and_, "or": operator.or_, "xor": operator.xor,
    "shl": lambda a, b: wrap(a << (b & 63)), "shr": lambda a, b: a >> (b & 63),
    "eq": lambda a, b: int(a == b), "ne": lambda a, b: int(a != b),
    "lt": lambda a, b: int(a < b), "le": lambda a, b: int(a <= b),
}
ARITHMETIC = ["add", "sub", "mul", "and", "or", "xor", "shl", "shr"]
# Operations that take one machine instruction, without special cases.
SIMPLE = ["add", "sub", "mul", "and", "or", "xor"]
COMPARISONS = ["eq", "ne", "lt", "le"]


def parse(source):
    memory, functions, code, labels = 0, {}, None, None
    for line in source.splitlines():
        words = line.split(";")[0].replace(",", " ").split()
        if not words:
            continue
        if words[0] == "memory":
            memory = int(words[1])
        elif words[0] == "func":
            code, labels = [], {}
            functions[words[1]] = (code, labels)
        elif words[0].endswith(":"):
            labels[words[0][:-1]] = len(code)
        else:
            code.append([int(w[1:]) if w[0] == "r" and w[1:].isdigit() else w for w in words])
    return memory, functions


class Result:
    def __init__(self, lines, trap, steps):
        self.lines, self.trap, self.steps = lines, trap, steps


def evaluate(source, args, max_steps=2_000_000):
    """Runs a program. Returns the lines it prints (main's result last) and its trap."""
    size, functions = parse(source)
    memory, out, steps = [0] * size, [], 0

    def frame(name, values):
        code, labels = functions[name]
        return [code, labels, 0, (list(values) + [0] * 16)[:16], None]

    current, stack = frame("main", args), []
    try:
        while True:
            code, labels, pc, r, _ = current
            while True:
                steps += 1
                if steps > max_steps:
                    raise TooLong()
                inst = code[pc]
                pc += 1
                op = inst[0]
                fn = OPS.get(op)
                if fn:
                    r[inst[1]] = fn(r[inst[2]], r[inst[3]])
                elif op == "const":
                    r[inst[1]] = int(inst[2])
                elif op == "mov":
                    r[inst[1]] = r[inst[2]]
                elif op == "jmp":
                    pc = labels[inst[1]]
                elif op == "jz":
                    if r[inst[1]] == 0:
                        pc = labels[inst[2]]
                elif op == "jnz":
                    if r[inst[1]] != 0:
                        pc = labels[inst[2]]
                elif op == "load":
                    if not 0 <= r[inst[2]] < size:
                        raise Trap(OOB)
                    r[inst[1]] = memory[r[inst[2]]]
                elif op == "store":
                    if not 0 <= r[inst[1]] < size:
                        raise Trap(OOB)
                    memory[r[inst[1]]] = r[inst[2]]
                elif op == "print":
                    out.append(r[inst[1]])
                elif op == "call":
                    if len(stack) + 1 >= MAX_DEPTH:
                        raise Trap(OVERFLOW)
                    current[2], current[4] = pc, inst[1]
                    stack.append(current)
                    current = frame(inst[2], [r[a] for a in inst[3:]])
                    break
                elif op == "ret":
                    value = r[inst[1]]
                    if not stack:
                        return Result([str(v) for v in out + [value]], None, steps)
                    current = stack.pop()
                    current[3][current[4]] = value
                    break
                else:
                    raise ValueError(f"unknown instruction {inst}")
    except Trap as trap:
        return Result([str(v) for v in out], str(trap), steps)


# ---------------------------------------------------------------- generator


INTERESTING = [0, 1, -1, 2, 3, 7, 10, 63, 64, 127, 128, -128, -129, 255, 4095, 4096, 65535, 65536, -65536,
               (1 << 31) - 1, 1 << 31, -(1 << 31), -(1 << 31) - 1, (1 << 32) - 1, 1 << 32, 0x1234_5678_9ABC_DEF0, MIN, MAX]


def random_value(rng):
    kind = rng.random()
    if kind < 0.4:
        return rng.choice(INTERESTING)
    if kind < 0.8:
        return rng.randint(-100, 100)
    return rng.randint(MIN, MAX)


class Generator:
    """Random programs that always finish. `features` is a subset of
    {"jumps", "calls", "memory", "print", "traps"}."""

    def __init__(self, rng, features, size, simple=False):
        self.rng, self.features, self.size, self.only_simple = rng, features, size, simple
        self.memory = 16

    def program(self):
        names = ["main"] + [f"f{i}" for i in range(1, self.rng.randint(2, 4) if "calls" in self.features else 1)]
        out = [f"memory {self.memory}"] if "memory" in self.features else []
        for i, name in enumerate(names):
            out += self.function(name, names[i + 1:])
        return "\n".join(out) + "\n"

    def function(self, name, callees):
        self.lines, self.labels, self.callees = [], 0, callees
        regs = list(range(4, 16))
        self.rng.shuffle(regs)
        self.counters, self.temp, rest = regs[:3], regs[3], regs[4:]
        self.pool = [0, 1, 2, 3] + rest[:self.rng.choice([0, 2, 8])]
        for r in self.pool[4:]:
            if self.rng.random() < 0.6:
                self.emit(f"const r{r}, {random_value(self.rng)}")
        self.block(self.size if name == "main" else max(3, self.size // 2), 0)
        # Mix every register into the result, so no mistake goes unnoticed.
        result = self.pool[0]
        for i, r in enumerate(self.pool[1:]):
            self.emit(f"{('sub', 'xor', 'add')[i % 3]} r{result}, r{r}, r{result}")
        self.emit(f"ret r{result}")
        return [f"func {name}"] + self.lines

    def emit(self, text):
        self.lines.append("  " + text)

    def label(self, prefix):
        self.labels += 1
        return f"{prefix}{self.labels}"

    def reg(self):
        return f"r{self.rng.choice(self.pool)}"

    def block(self, budget, depth):
        rng = self.rng
        while budget > 0:
            kind = rng.random()
            if "jumps" in self.features and kind < 0.12 and depth < 3 and budget > 4:
                inner = rng.randint(2, budget - 2)
                self.loop(inner, depth)
                budget -= inner + 2
            elif "jumps" in self.features and kind < 0.27 and budget > 4 and depth < 4:
                inner = rng.randint(2, budget - 2)
                self.branch(inner, depth)
                budget -= inner + 2
            elif self.callees and kind < 0.36:
                args = "".join(f", {self.reg()}" for _ in range(rng.randint(0, 4)))
                self.emit(f"call {self.reg()}, {rng.choice(self.callees)}{args}")
                budget -= 1
            elif "memory" in self.features and kind < 0.48:
                index = f"r{self.temp}"
                if "traps" in self.features and rng.random() < 0.15:
                    index = self.reg()
                else:
                    self.emit(f"const {index}, {self.memory - 1}")
                    self.emit(f"and {index}, {index}, {self.reg()}")
                self.emit(f"load {self.reg()}, {index}" if rng.random() < 0.5 else f"store {index}, {self.reg()}")
                budget -= 1
            elif "print" in self.features and kind < 0.52:
                self.emit(f"print {self.reg()}")
                budget -= 1
            else:
                self.simple()
                budget -= 1

    def simple(self):
        rng = self.rng
        kind = rng.random()
        if kind < 0.15:
            self.emit(f"const {self.reg()}, {random_value(rng)}")
        elif kind < 0.22:
            self.emit(f"mov {self.reg()}, {self.reg()}")
        elif self.only_simple:
            self.emit(f"{rng.choice(SIMPLE)} {self.reg()}, {self.reg()}, {self.reg()}")
        elif kind < 0.32:
            divisor = f"r{self.temp}"
            if "traps" in self.features and rng.random() < 0.3:
                divisor = self.reg()
            elif rng.random() < 0.3:
                self.emit(f"const {divisor}, {rng.choice([-1, 1, 2, 3, -7, 10, MIN])}")
            else:
                self.emit(f"const {divisor}, 1")
                self.emit(f"or {divisor}, {divisor}, {self.reg()}")
            self.emit(f"{rng.choice(['div', 'rem'])} {self.reg()}, {self.reg()}, {divisor}")
        elif kind < 0.42:
            self.emit(f"{rng.choice(COMPARISONS)} {self.reg()}, {self.reg()}, {self.reg()}")
        else:
            self.emit(f"{rng.choice(ARITHMETIC)} {self.reg()}, {self.reg()}, {self.reg()}")

    def branch(self, budget, depth):
        rng = self.rng
        other, end = self.label("else"), self.label("end")
        test = self.reg()
        if rng.random() < 0.7:
            test = rng.choice([f"r{self.temp}", test])
            self.emit(f"{rng.choice(COMPARISONS)} {test}, {self.reg()}, {self.reg()}")
        self.emit(f"{rng.choice(['jz', 'jnz'])} {test}, {other}")
        self.block(budget // 2, depth + 1)
        self.emit(f"jmp {end}")
        self.lines.append(f"{other}:")
        self.block(budget - budget // 2, depth + 1)
        self.lines.append(f"{end}:")

    def loop(self, budget, depth):
        # self.counters[depth] is only used by this loop.
        counter, top = f"r{self.counters[depth % 3]}", self.label("loop")
        if depth >= 3:
            return self.block(budget, depth)
        self.emit(f"const {counter}, {self.rng.randint(1, 6)}")
        self.lines.append(f"{top}:")
        self.block(budget, depth + 1)
        self.emit(f"const r{self.temp}, 1")
        self.emit(f"sub {counter}, {counter}, r{self.temp}")
        self.emit(f"jnz {counter}, {top}")


def random_program(rng, features, size, max_steps=20_000, simple=False):
    """Returns (source, args, expected result)."""
    while True:
        source = Generator(rng, features, size, simple).program()
        args = [random_value(rng) for _ in range(rng.randint(0, 4))]
        try:
            return source, args, evaluate(source, args, max_steps)
        except TooLong:
            continue


def shrink(source, still_fails, deadline):
    """Removes lines for as long as the program still fails."""
    lines = source.splitlines()
    chunk = max(1, len(lines) // 4)
    while True:
        i, removed = 0, False
        while i < len(lines) and not deadline():
            candidate = lines[:i] + lines[i + chunk:]
            if still_fails("\n".join(candidate) + "\n"):
                lines, removed = candidate, True
            else:
                i += chunk
        if deadline() or (chunk == 1 and not removed):
            return "\n".join(lines) + "\n"
        chunk = max(1, chunk // 2)


def is_valid(source):
    """Whether a shrunk program is still well formed."""
    try:
        _, functions = parse(source)
        if "main" not in functions:
            return False
        for code, labels in functions.values():
            if not code or code[-1][0] not in ("ret", "jmp"):
                return False
            for inst in code:
                if inst[0] in ("jmp", "jz", "jnz") and inst[-1] not in labels:
                    return False
                if inst[0] == "call" and inst[2] not in functions:
                    return False
            if any(at >= len(code) for at in labels.values()):
                return False
        return True
    except (ValueError, IndexError, TypeError, AttributeError):
        return False
