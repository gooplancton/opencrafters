"""A small RV32I assembler, disassembler and reference model."""

import re

M32 = 0xFFFFFFFF

ABI = "zero ra sp gp tp t0 t1 t2 s0 s1 a0 a1 a2 a3 a4 a5 a6 a7 s2 s3 s4 s5 s6 s7 s8 s9 s10 s11 t3 t4 t5 t6".split()
REGS = {name: i for i, name in enumerate(ABI)}
REGS.update({f"x{i}": i for i in range(32)})
REGS["fp"] = 8

OP_IMM = {"addi": 0, "slti": 2, "sltiu": 3, "xori": 4, "ori": 6, "andi": 7}
SHIFT_IMM = {"slli": (1, 0x00), "srli": (5, 0x00), "srai": (5, 0x20)}
OP = {"add": (0, 0x00), "sub": (0, 0x20), "sll": (1, 0x00), "slt": (2, 0x00), "sltu": (3, 0x00),
      "xor": (4, 0x00), "srl": (5, 0x00), "sra": (5, 0x20), "or": (6, 0x00), "and": (7, 0x00)}
LOADS = {"lb": 0, "lh": 1, "lw": 2, "lbu": 4, "lhu": 5}
STORES = {"sb": 0, "sh": 1, "sw": 2}
BRANCHES = {"beq": 0, "bne": 1, "blt": 4, "bge": 5, "bltu": 6, "bgeu": 7}


def sext(value, bits):
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


# ---------------------------------------------------------------- assembler


def _r(f7, rs2, rs1, f3, rd, op):
    return f7 << 25 | rs2 << 20 | rs1 << 15 | f3 << 12 | rd << 7 | op


def _i(imm, rs1, f3, rd, op):
    assert -2048 <= imm <= 2047, f"immediate out of range: {imm}"
    return (imm & 0xFFF) << 20 | rs1 << 15 | f3 << 12 | rd << 7 | op


def _s(imm, rs2, rs1, f3):
    assert -2048 <= imm <= 2047, f"offset out of range: {imm}"
    imm &= 0xFFF
    return imm >> 5 << 25 | rs2 << 20 | rs1 << 15 | f3 << 12 | (imm & 31) << 7 | 0x23


def _b(imm, rs2, rs1, f3):
    assert -4096 <= imm <= 4094 and imm % 2 == 0, f"branch out of range: {imm}"
    return ((imm >> 12 & 1) << 31 | (imm >> 5 & 0x3F) << 25 | rs2 << 20 | rs1 << 15 | f3 << 12
            | (imm >> 1 & 0xF) << 8 | (imm >> 11 & 1) << 7 | 0x63)


def _j(imm, rd):
    assert -(1 << 20) <= imm < 1 << 20 and imm % 2 == 0, f"jump out of range: {imm}"
    return ((imm >> 20 & 1) << 31 | (imm >> 1 & 0x3FF) << 21 | (imm >> 11 & 1) << 20
            | (imm >> 12 & 0xFF) << 12 | rd << 7 | 0x6F)


def _expand(op, args):
    """Expands pseudo-instructions into (op, args) pairs."""
    if op == "nop":
        return [("addi", ["x0", "x0", "0"])]
    if op == "mv":
        return [("addi", [args[0], args[1], "0"])]
    if op == "li":
        value = sext(int(args[1], 0), 32)
        if -2048 <= value <= 2047:
            return [("addi", [args[0], "x0", str(value)])]
        low = sext(value, 12)
        out = [("lui", [args[0], str((value - low) >> 12 & 0xFFFFF)])]
        return out + ([("addi", [args[0], args[0], str(low)])] if low else [])
    if op == "j":
        return [("jal", ["x0", args[0]])]
    if op == "call":
        return [("jal", ["ra", args[0]])]
    if op == "ret":
        return [("jalr", ["x0", "0(ra)"])]
    if op == "beqz":
        return [("beq", [args[0], "x0", args[1]])]
    if op == "bnez":
        return [("bne", [args[0], "x0", args[1]])]
    return [(op, args)]


def assemble(source):
    """Assembles a program (a string, or a list of lines) at address 0. Returns a list of words."""
    lines = source.split("\n") if isinstance(source, str) else source
    labels, items, pc = {}, [], 0
    for line in lines:
        line = line.split("#")[0].strip()
        while m := re.match(r"([A-Za-z_.][\w.]*):\s*", line):
            labels[m.group(1)] = pc
            line = line[m.end():]
        if not line:
            continue
        op, _, rest = line.partition(" ")
        args = [a.strip() for a in rest.split(",")] if rest.strip() else []
        for item in _expand(op, args):
            items.append((pc, *item))
            pc += 4

    def reg(name):
        return REGS[name]

    def num(text):
        return labels[text] if text in labels else int(text, 0)

    def target(text, pc):
        return labels[text] - pc if text in labels else int(text, 0)

    def mem(text):
        m = re.fullmatch(r"(.*)\((\w+)\)", text)
        return num(m.group(1) or "0"), reg(m.group(2))

    words = []
    for pc, op, a in items:
        if op in OP:
            f3, f7 = OP[op]
            w = _r(f7, reg(a[2]), reg(a[1]), f3, reg(a[0]), 0x33)
        elif op in OP_IMM:
            w = _i(num(a[2]), reg(a[1]), OP_IMM[op], reg(a[0]), 0x13)
        elif op in SHIFT_IMM:
            f3, f7 = SHIFT_IMM[op]
            w = _r(f7, num(a[2]) & 31, reg(a[1]), f3, reg(a[0]), 0x13)
        elif op in LOADS:
            offset, base = mem(a[1])
            w = _i(offset, base, LOADS[op], reg(a[0]), 0x03)
        elif op in STORES:
            offset, base = mem(a[1])
            w = _s(offset, reg(a[0]), base, STORES[op])
        elif op in BRANCHES:
            w = _b(target(a[2], pc), reg(a[1]), reg(a[0]), BRANCHES[op])
        elif op == "lui":
            w = (num(a[1]) & 0xFFFFF) << 12 | reg(a[0]) << 7 | 0x37
        elif op == "auipc":
            w = (num(a[1]) & 0xFFFFF) << 12 | reg(a[0]) << 7 | 0x17
        elif op == "jal":
            w = _j(target(a[1], pc), reg(a[0]))
        elif op == "jalr":
            offset, base = mem(a[1])
            w = _i(offset, base, 0, reg(a[0]), 0x67)
        elif op == "fence":
            w = 0x0FF0000F
        elif op == "ecall":
            w = 0x00000073
        elif op == ".word":
            w = num(a[0]) & M32
        else:
            raise ValueError(f"unknown instruction: {op}")
        words.append(w)
    return words


# ---------------------------------------------------------------- decoding


def fields(w):
    return {"op": w & 0x7F, "rd": w >> 7 & 31, "f3": w >> 12 & 7, "rs1": w >> 15 & 31, "rs2": w >> 20 & 31, "f7": w >> 25}


def immediate(w):
    """The sign-extended immediate, or None for formats without one."""
    op = w & 0x7F
    if op in (0x13, 0x03, 0x67):
        return sext(w >> 20, 12)
    if op == 0x23:
        return sext(w >> 25 << 5 | (w >> 7 & 31), 12)
    if op == 0x63:
        return sext((w >> 31) << 12 | (w >> 7 & 1) << 11 | (w >> 25 & 0x3F) << 5 | (w >> 8 & 15) << 1, 13)
    if op in (0x37, 0x17):
        return sext(w & 0xFFFFF000, 32)
    if op == 0x6F:
        return sext((w >> 31) << 20 | (w >> 12 & 0xFF) << 12 | (w >> 20 & 1) << 11 | (w >> 21 & 0x3FF) << 1, 21)
    return None


_OP_NAMES = {v: k for k, v in OP.items()}
_IMM_NAMES = {v: k for k, v in OP_IMM.items()}
_SHIFT_NAMES = {v: k for k, v in SHIFT_IMM.items()}
_LOAD_NAMES = {v: k for k, v in LOADS.items()}
_STORE_NAMES = {v: k for k, v in STORES.items()}
_BRANCH_NAMES = {v: k for k, v in BRANCHES.items()}


def disassemble(w, pc=0):
    f, imm = fields(w), immediate(w)
    op, rd, f3, rs1, rs2, f7 = f["op"], f["rd"], f["f3"], f["rs1"], f["rs2"], f["f7"]
    if w == 0x13:
        return "nop"
    if op == 0x33 and (f3, f7) in _OP_NAMES:
        return f"{_OP_NAMES[f3, f7]} x{rd}, x{rs1}, x{rs2}"
    if op == 0x13:
        if (f3, f7) in _SHIFT_NAMES:
            return f"{_SHIFT_NAMES[f3, f7]} x{rd}, x{rs1}, {rs2}"
        if f3 in _IMM_NAMES:
            return f"{_IMM_NAMES[f3]} x{rd}, x{rs1}, {imm}"
    if op == 0x03 and f3 in _LOAD_NAMES:
        return f"{_LOAD_NAMES[f3]} x{rd}, {imm}(x{rs1})"
    if op == 0x23 and f3 in _STORE_NAMES:
        return f"{_STORE_NAMES[f3]} x{rs2}, {imm}(x{rs1})"
    if op == 0x63 and f3 in _BRANCH_NAMES:
        return f"{_BRANCH_NAMES[f3]} x{rs1}, x{rs2}, 0x{(pc + imm) & M32:x}"
    if op in (0x37, 0x17):
        return f"{'lui' if op == 0x37 else 'auipc'} x{rd}, 0x{w >> 12:x}"
    if op == 0x6F:
        return f"jal x{rd}, 0x{(pc + imm) & M32:x}"
    if op == 0x67 and f3 == 0:
        return f"jalr x{rd}, {imm}(x{rs1})"
    if op == 0x0F:
        return "fence"
    if w == 0x73:
        return "ecall"
    return f".word 0x{w:08x}"


# ---------------------------------------------------------------- reference model


class Retired:
    """One executed instruction, as the reference model saw it."""

    __slots__ = ("pc", "word", "rd", "value", "next_pc", "store", "load_addr", "a", "b")

    @property
    def op(self):
        return self.word & 0x7F

    @property
    def redirects(self):
        return self.next_pc != (self.pc + 4) & M32

    def sources(self):
        """The registers this instruction really reads (x0 excluded)."""
        f = fields(self.word)
        regs = set()
        if f["op"] in (0x33, 0x13, 0x03, 0x23, 0x63, 0x67):
            regs.add(f["rs1"])
        if f["op"] in (0x33, 0x23, 0x63):
            regs.add(f["rs2"])
        return regs - {0}

    def text(self):
        return disassemble(self.word, self.pc)


class IllegalProgram(Exception):
    """The program under test left the subset the model supports: a tester bug."""


class Model:
    """An RV32I instruction set simulator. Memory is a list of 32-bit words at address 0."""

    def __init__(self, words, size=16384):
        self.mem = list(words) + [0] * (size - len(words))
        self.regs = [0] * 32
        self.pc = 0

    def step(self):
        pc, x = self.pc, self.regs
        if pc % 4 or pc >> 2 >= len(self.mem):
            raise IllegalProgram(f"pc 0x{pc:x}")
        w = self.mem[pc >> 2]
        f, imm = fields(w), immediate(w)
        op, rd, f3 = f["op"], f["rd"], f["f3"]
        a, b = x[f["rs1"]], x[f["rs2"]]
        r = Retired()
        r.pc, r.word, r.store, r.load_addr, r.a, r.b = pc, w, None, None, a, b
        value, next_pc = None, pc + 4
        if op in (0x33, 0x13):
            y = b if op == 0x33 else imm & M32
            alt = w >> 30 & 1 and (op == 0x33 or f3 == 5)
            sh = y & 31
            if f3 == 0:
                value = a - y if alt else a + y
            elif f3 == 1:
                value = a << sh
            elif f3 == 2:
                value = int(sext(a, 32) < sext(y, 32))
            elif f3 == 3:
                value = int(a < y)
            elif f3 == 4:
                value = a ^ y
            elif f3 == 5:
                value = sext(a, 32) >> sh if alt else a >> sh
            elif f3 == 6:
                value = a | y
            else:
                value = a & y
        elif op == 0x37:
            value = imm
        elif op == 0x17:
            value = pc + imm
        elif op == 0x6F:
            value, next_pc = pc + 4, pc + imm
        elif op == 0x67:
            value, next_pc = pc + 4, a + imm & ~1
        elif op == 0x63:
            sa, sb = sext(a, 32), sext(b, 32)
            taken = {0: a == b, 1: a != b, 4: sa < sb, 5: sa >= sb, 6: a < b, 7: a >= b}[f3]
            if taken:
                next_pc = pc + imm
        elif op == 0x03:
            addr = a + imm & M32
            r.load_addr = addr
            size = 1 << (f3 & 3)
            word = self._read(addr, size)
            raw = word >> 8 * (addr & 3)
            value = raw if f3 == 2 else (raw & (1 << 8 * size) - 1 if f3 & 4 else sext(raw, 8 * size))
        elif op == 0x23:
            addr = a + imm & M32
            size = 1 << f3
            word = self._read(addr, size)
            shift, bits = 8 * (addr & 3), (1 << 8 * size) - 1
            mask = (1 << size) - 1 << (addr & 3)
            data = (b & bits) << shift
            self.mem[addr >> 2] = word & ~(bits << shift) & M32 | data
            r.store = (addr, mask, data)
        elif op == 0x0F or w == 0x73:
            pass
        else:
            raise IllegalProgram(f"instruction 0x{w:08x} at 0x{pc:x}")
        r.rd = rd if value is not None else 0
        r.value = value & M32 if value is not None and rd else 0
        if r.rd:
            x[rd] = r.value
        r.next_pc = next_pc & M32
        self.pc = r.next_pc
        return r

    def _read(self, addr, size):
        if addr % size or addr >> 2 >= len(self.mem):
            raise IllegalProgram(f"access to 0x{addr:x} at pc 0x{self.pc:x}")
        return self.mem[addr >> 2]

    def run(self, limit=200000):
        """Runs until an ecall or a jump to itself (both included). Returns the retired instructions."""
        trace = []
        while len(trace) < limit:
            r = self.step()
            trace.append(r)
            if r.word == 0x73 or r.next_pc == r.pc:
                return trace
        raise IllegalProgram("the program never ends")
