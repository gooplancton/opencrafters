#!/usr/bin/env python3
"""Tester for "Build your own RISC-V CPU".

Implements the CodeCrafters tester protocol: reads CODECRAFTERS_REPOSITORY_DIR
and CODECRAFTERS_TEST_CASES_JSON, runs the listed stages in order, stops at
the first failure and exits non-zero if any stage failed.

The building blocks (ALU, register file...) are simulated cycle by cycle (see
sim.py). CPUs run whole programs (see core.py), and every instruction they
retire is compared with a reference model (see rv32.py).
"""

import glob
import json
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import programs  # noqa: E402
from core import RESET_CYCLES, Core, Program, hex32  # noqa: E402
from rv32 import BRANCHES, LOADS, M32, OP, OP_IMM, SHIFT_IMM, STORES, assemble, disassemble, fields, immediate, sext  # noqa: E402
from sim import Logger, Simulation, TestFailed  # noqa: E402

# Ports of every module. Outputs are listed in the order a Spade unit must
# return them (as a struct or tuple); later stages may append outputs.
MODULES = {
    "alu": ([("a", 32), ("b", 32), ("op", 4)], [("result", 32)]),
    "regfile": ([("rs1", 5), ("rs2", 5), ("we", 1), ("rd", 5), ("wdata", 32)], [("rs1_data", 32), ("rs2_data", 32)]),
    "imm_gen": ([("instr", 32)], [("imm", 32)]),
    "branch_predictor": (
        [("rst", 1), ("pc", 32), ("update_valid", 1), ("update_pc", 32), ("update_taken", 1), ("update_target", 32)],
        [("predict_taken", 1), ("predict_target", 32)]),
}
FETCH = [("imem_addr", 32), ("retire_valid", 1), ("retire_pc", 32), ("retire_rd", 5), ("retire_wdata", 32)]
LOAD = FETCH + [("dmem_addr", 32)]
STORE = LOAD + [("dmem_wdata", 32), ("dmem_wmask", 4)]
HALT = STORE + [("halted", 1)]
SOC = [("imem_addr", 32), ("tx", 1), ("dmem_addr", 32), ("dmem_wdata", 32), ("dmem_wmask", 4)]
CPU_INPUTS = [("rst", 1), ("imem_rdata", 32)]
DMEM_INPUT = [("dmem_rdata", 32)]

CORNERS = [0, 1, 2, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0xFFFFFFFE, 0x55555555, 0xAAAAAAAA, 0x7FF, 0x800, 0xFFFFF800]
DATA = 0x1000  # where test programs keep their data


class Ctx:
    def __init__(self, log, repo, rng):
        self.log, self.repo, self.rng = log, repo, rng
        self.sims = []

    def sim(self, module):
        inputs, outputs = MODULES[module]
        lint(self.log, self.repo, module)
        s = Simulation(self.log, self.repo, module, inputs, outputs)
        self.sims.append(s)
        return s

    def core(self, required, module="cpu"):
        lint(self.log, self.repo, module)
        if module == "soc":
            return Core.get(self.log, self.repo, module, CPU_INPUTS + DMEM_INPUT + [("divisor", 16)], [], SOC, SOC)
        needs_dmem = len(required) > len(FETCH)
        return Core.get(self.log, self.repo, module, CPU_INPUTS + (DMEM_INPUT if needs_dmem else []), [] if needs_dmem else DMEM_INPUT,
                        required, STORE if module == "cpu_pipelined" else HALT)

    def value(self):
        """A random operand: often a corner case, sometimes a small number."""
        k = self.rng.random()
        if k < 0.35:
            return self.rng.choice(CORNERS)
        return self.rng.randint(-20, 20) & M32 if k < 0.5 else self.rng.getrandbits(32)

    def close(self):
        for s in self.sims:
            s.close()


def lint(log, repo, module):
    """Runs Verilator's linter on hand-written SystemVerilog, if available."""
    sources = sorted(glob.glob(os.path.join(repo, "src/**/*.sv"), recursive=True))
    if not sources or module in lint.done:
        return
    lint.done.add(module)
    try:
        proc = subprocess.run(
            ["verilator", "--lint-only", "-Wno-fatal", "-Wno-DECLFILENAME", "-Wno-MULTITOP", "--top-module", module, *sources],
            capture_output=True, text=True, cwd=repo, timeout=60,
        )
    except FileNotFoundError:
        return
    output = [line for line in (proc.stdout + proc.stderr).splitlines() if line.strip()]
    warnings = [line for line in output if line.startswith("%Warning")]
    if proc.returncode != 0:
        raise TestFailed("Verilator found errors in your design:\n" + "\n".join(output[:25]))
    if warnings:
        log.plain(f"Verilator lint: {len(warnings)} warning(s) (they don't fail the test, but they're often bugs):")
        for line in [line for line in output if not line.startswith("%Error: Exiting")][:12]:
            log.plain("  " + line)


lint.done = set()


# ---------------------------------------------------------------- building blocks


ALU_OPS = {f3 | (8 if f7 else 0): name for name, (f3, f7) in OP.items()}


def alu_model(op, a, b):
    sh = b & 31
    return {
        "add": a + b, "sub": a - b, "sll": a << sh, "slt": int(sext(a, 32) < sext(b, 32)), "sltu": int(a < b),
        "xor": a ^ b, "srl": a >> sh, "sra": sext(a, 32) >> sh, "or": a | b, "and": a & b,
    }[ALU_OPS[op]] & M32


def test_al1(cx):
    s = cx.sim("alu")
    for op, name in sorted(ALU_OPS.items(), key=lambda kv: list(OP).index(kv[1])):
        pairs = [(7, 3), (3, 7), (0x80000000, 4), (0xFFFFFFFF, 1), (1, 0xFFFFFFFF), (0x80000000, 0x7FFFFFFF), (0xF0F0F0F0, 0x00000024)]
        pairs += [(cx.value(), cx.value()) for _ in range(40)]
        for a, b in pairs:
            want = alu_model(op, a, b)
            got = s.step(a=a, b=b, op=op)["result"]
            if got != want:
                s.fail(f"{name.upper()} (op = {op:04b}) with a = {hex32(a)} and b = {hex32(b)}: expected {hex32(want)}, got {hex32(got)}",
                       expected={"result": [None] * (s.cycle - 1) + [want]}, window=14)
        cx.log.success(f"✓ {name.upper()} ({len(pairs)} operand pairs)")


def test_rf2(cx):
    s = cx.sim("regfile")
    out = s.step(rs1=0, rs2=0)
    if out["rs1_data"] != 0 or out["rs2_data"] != 0:
        s.fail(f"x0 must read as 0, even before anything is written: got {hex32(out['rs1_data'])} and {hex32(out['rs2_data'])}")
    model = {0: 0}
    exp = {"rs1_data": [0], "rs2_data": [0]}

    def step(**v):
        out = s.step(**v)
        for port in ("rs1", "rs2"):
            exp[port + "_data"].append(model.get(v[port]))
        for port in ("rs1", "rs2"):
            want, got, n = model.get(v[port]), out[port + "_data"], v[port]
            if want is not None and got != want:
                if n == 0:
                    why = "x0 always reads as 0, and writes to it are ignored"
                elif v["we"] and v["rd"] == n and got == v["wdata"]:
                    why = "a write only shows up in the next cycle: until then, reads return the old value"
                else:
                    why = "the last value written to it"
                s.fail(f"At cycle {s.cycle - 1}, expected `{port}_data` to be {hex32(want)} (x{n}: {why}), got {hex32(got)}", expected=exp, window=14)
        if v["we"] and v["rd"]:
            model[v["rd"]] = v["wdata"]

    order = list(range(32))
    cx.rng.shuffle(order)
    for rd in order:
        step(rs1=cx.rng.choice(list(model)), rs2=0, we=1, rd=rd, wdata=cx.rng.getrandbits(32) | 1)
    for n in range(32):
        step(rs1=n, rs2=31 - n, we=0, rd=n, wdata=cx.rng.getrandbits(32))
    cx.log.success("✓ All 32 registers keep their values, and x0 is always 0")
    for _ in range(500):
        rd = cx.rng.randrange(32)
        rs1 = rd if cx.rng.random() < 0.3 else cx.rng.randrange(32)
        step(rs1=rs1, rs2=cx.rng.randrange(32), we=int(cx.rng.random() < 0.7), rd=rd, wdata=cx.rng.getrandbits(32))
    cx.log.success("✓ Random reads and writes, including reads of the register being written")


def test_im3(cx):
    s = cx.sim("imm_gen")
    rng = cx.rng
    formats = [("I", (0x13, 0x03, 0x67)), ("S", (0x23,)), ("B", (0x63,)), ("U", (0x37, 0x17)), ("J", (0x6F,))]
    for name, opcodes in formats:
        # One bit of the instruction at a time first: misplaced bits are easy to spot.
        words = [1 << bit | opcode for opcode in opcodes for bit in range(7, 32)]
        words += [rng.getrandbits(25) << 7 | rng.choice(opcodes) for _ in range(80)]
        for w in words:
            if w & 0x7F == 0x67:
                w &= ~0x7000  # jalr's funct3 is always 0
            want = immediate(w) & M32
            got = s.step(instr=w)["imm"]
            if got != want:
                s.fail(f"{name}-type immediate of 0x{w:08x} (`{disassemble(w)}`): expected {hex32(want)} ({sext(want, 32)}), got {hex32(got)}",
                       expected={"imm": [None] * (s.cycle - 1) + [want]}, window=14)
        cx.log.success(f"✓ {name}-type immediates ({len(words)} instructions)")


# ---------------------------------------------------------------- generating programs


ALU_MNEMONICS = list(OP) + list(OP_IMM) + list(SHIFT_IMM) + ["lui", "auipc"]


class Gen:
    """Writes random programs. Every register is initialized before it's read.

    distance: how many instructions must separate a register's write from its
    next read (0: none, so consecutive instructions may depend on each other)."""

    def __init__(self, cx, distance=0, dense=False):
        self.cx, self.rng = cx, cx.rng
        self.distance, self.dense = distance, dense
        self.lines, self.recent, self.labels = [], [], 0
        self.load_target = None  # set after a load, when load-use pairs aren't allowed
        self.pool = list(range(1, 29))  # x29-x31 are reserved (pointers, counters)

    def emit(self, text, rd=None):
        self.lines.append(text)
        self.recent.append(rd)

    def init(self):
        values = {n: self.cx.value() for n in self.pool}
        values[31] = DATA + 64
        for n, v in values.items():
            self.emit(f"lui x{n}, {(v - sext(v, 12)) >> 12 & 0xFFFFF}", n)
        for n, v in values.items():
            self.emit(f"addi x{n}, x{n}, {sext(v, 12)}", n)
        for _ in range(self.distance):
            self.emit("nop")
        return self

    def src(self):
        recent = self.recent[-self.distance:] if self.distance else []
        avoid = {r for r in recent if r} | {self.load_target}
        if self.dense and self.rng.random() < 0.6:  # read something written just now
            fresh = [r for r in self.recent[-3:] if r and r not in avoid]
            if fresh:
                return self.rng.choice(fresh)
        if self.rng.random() < 0.05:
            return 0
        return self.rng.choice([r for r in self.pool if r not in avoid])

    def alu(self, op=None):
        rng = self.rng
        op = op or rng.choice(ALU_MNEMONICS)
        rd = 0 if rng.random() < 0.05 else rng.choice(self.pool)
        if op in OP:
            text = f"{op} x{rd}, x{self.src()}, x{self.src()}"
        elif op in OP_IMM:
            text = f"{op} x{rd}, x{self.src()}, {rng.choice([0, 1, -1, 2047, -2048, rng.randint(-2048, 2047), rng.randint(-2048, 2047)])}"
        elif op in SHIFT_IMM:
            text = f"{op} x{rd}, x{self.src()}, {rng.randrange(32)}"
        else:
            text = f"{op} x{rd}, {rng.choice([0, 1, 0x80000, 0xFFFFF, rng.getrandbits(20)])}"
        self.load_target = None
        self.emit(text, rd)

    def load(self, op=None, use_after=True):
        op = op or self.rng.choice(list(LOADS))
        rd = self.rng.choice(self.pool)
        self.load_target = None
        self.emit(f"{op} x{rd}, {self.offset(op)}(x31)", rd)
        self.load_target = None if use_after else rd

    def store(self, op=None):
        op = op or self.rng.choice(list(STORES))
        src = self.src()
        self.load_target = None
        self.emit(f"{op} x{src}, {self.offset(op)}(x31)")

    def offset(self, op):
        size = 1 << ((LOADS.get(op, 0) | STORES.get(op, 0)) & 3)
        return self.rng.randrange(-64 // size, 64 // size) * size

    def label(self):
        self.labels += 1
        return f"L{self.labels}"

    def branch(self, body=None):
        """A forward branch over a few instructions."""
        label = self.label()
        a = self.src()
        b = a if self.rng.random() < 0.3 else self.src()
        self.load_target = None
        self.emit(f"{self.rng.choice(list(BRANCHES))} x{a}, x{b}, {label}")
        for _ in range(self.rng.randint(1, 4)):
            (body or self.alu)()
        self.lines.append(f"{label}:")

    def jump(self):
        label = self.label()
        rd = self.rng.choice([0, 1, 5])
        self.load_target = None
        self.emit(f"jal x{rd}, {label}", rd)
        for _ in range(self.rng.randint(1, 3)):
            self.alu()
        self.lines.append(f"{label}:")

    def loop(self, count, body):
        label = self.label()
        self.load_target = None
        self.emit(f"addi x30, x0, {count}", 30)
        self.lines.append(f"{label}:")
        for f in body:
            f()
        self.load_target = None
        self.emit("addi x30, x30, -1", 30)
        self.emit(f"bne x30, x0, {label}")

    def program(self, name):
        return Program(name, assemble(self.lines), data=[self.rng.getrandbits(32) for _ in range(32)], data_at=DATA)


def run_all(cx, core, progs, **kwargs):
    for p in progs:
        core.run(p, max_cycles=len(p.trace) * 8 + 100, **kwargs)
        cx.log.success(f"✓ {p.name} ({len(p.trace):,} instructions)")


# ---------------------------------------------------------------- single-cycle CPU


def test_fe4(cx):
    core = cx.core(FETCH)
    progs = [Program("A first program", assemble("""
        addi x1, x0, 5
        addi x2, x0, 7
        add  x3, x1, x2
        sub  x4, x1, x2
        addi x0, x1, 1
        add  x5, x0, x0
        lui  x6, 0x12345
        addi x6, x6, 0x678
        auipc x7, 1
    """))]
    for title, ops in (("Register-immediate instructions", list(OP_IMM) + list(SHIFT_IMM)), ("Register-register instructions", list(OP)),
                       ("LUI and AUIPC", ["lui", "auipc"])):
        g = Gen(cx).init()
        for op in ops * (3 if len(ops) > 2 else 8):
            g.alu(op)
        progs.append(g.program(title))
    g = Gen(cx, dense=True).init()
    for _ in range(300):
        g.alu()
    progs.append(g.program("A random program"))
    run_all(cx, core, progs)


def test_br5(cx):
    core = cx.core(FETCH)
    progs = []
    pairs = [(5, 5), (3, 5), (5, 3), (-1, 1), (1, -1), (0x7FFFFFFF, 0x80000000), (0x80000000, 0x7FFFFFFF)]
    for op in BRANCHES:
        lines = []
        for i, (a, b) in enumerate(pairs):
            lines += [f"li x1, {a}", f"li x2, {b}", f"{op} x1, x2, T{i}", f"addi x3, x0, {i}", f"T{i}:", f"addi x4, x0, {i}"]
        progs.append(Program(f"{op.upper()} with {len(pairs)} operand pairs", assemble(lines)))
    a, b = cx.rng.randint(20, 90), cx.rng.randint(20, 90)
    progs.append(Program(f"Greatest common divisor of {a} and {b}", assemble(f"""
        addi x1, x0, {a}
        addi x2, x0, {b}
        loop: beq x1, x2, done
        blt  x1, x2, swap
        sub  x1, x1, x2
        beq  x0, x0, loop
        swap: sub x2, x2, x1
        bne  x2, x0, loop
        done: add x10, x1, x0
    """)))
    g = Gen(cx, dense=True).init()
    g.loop(4, [g.alu, g.branch, g.branch, g.alu] * 5)
    progs.append(g.program("A random program with branches"))
    run_all(cx, core, progs)


CALLS = """
        li   sp, 0x2000
        jal  x0, main
        double: add a0, a0, a0
        jalr x0, 0(ra)
        main: addi a0, x0, {n}
        jal  ra, double
        jal  ra, double
        auipc x5, 0
        jalr x5, 13(x5)
        addi a0, x0, -1
        addi x6, a0, 1
        jal  x7, over
        back: jal x0, end
        over: jalr x7, 0(x7)
        addi a0, x0, -1
        end: addi x8, a0, 0
"""


def test_jp6(cx):
    core = cx.core(FETCH)
    progs = [Program("Jumps, calls and returns", assemble(CALLS.replace("li   sp, 0x2000", "nop").format(n=cx.rng.randint(5, 50))))]
    g = Gen(cx, dense=True).init()
    g.loop(3, [g.alu, g.jump, g.branch] * 8)
    progs.append(g.program("A random program with jumps"))
    run_all(cx, core, progs)


def directed_loads():
    lines = ["lui x31, 1", "addi x31, x31, 64"]
    for op, f3 in LOADS.items():
        size = 1 << (f3 & 3)
        for base in (0, 4):
            lines += [f"{op} x{5 + lane}, {base + lane}(x31)" for lane in range(0, 4, size)]
    return lines + ["lw x5, -64(x31)", "lh x6, -2(x31)"]


def test_ld7(cx):
    core = cx.core(LOAD)
    data = [cx.rng.getrandbits(32) for _ in range(32)]
    data[16:18] = [0x807F01FF, 0x7F80FE01]
    progs = [Program("Every load, from every byte lane", assemble(directed_loads()), data=data, data_at=DATA)]
    g = Gen(cx, dense=True).init()
    g.loop(3, [g.load, g.alu, g.load, g.branch] * 8)
    progs.append(g.program("A random program with loads"))
    run_all(cx, core, progs)


def test_st8(cx):
    core = cx.core(STORE)
    lines = ["lui x31, 1", "addi x31, x31, 64", "li x5, 0x8899aabb", "li x6, 0x11223344"]
    for op, f3 in STORES.items():
        size = 1 << f3
        for lane in range(0, 4, size):
            lines += ["sw x5, 0(x31)", f"{op} x6, {lane}(x31)", "lw x7, 0(x31)"]
    lines += ["sw x6, -64(x31)", "lbu x8, -61(x31)"]
    progs = [Program("Every store, to every byte lane", assemble(lines), data=[0] * 32, data_at=DATA)]
    g = Gen(cx, dense=True).init()
    g.loop(4, [g.store, g.load, g.alu, g.store, g.branch, g.load] * 6)
    progs.append(g.program("A random program with loads and stores"))
    run_all(cx, core, progs)


def compiled(name, words, ecall=True):
    """A compiled C program; without ecall, it ends at the pc of its ecall instead."""
    if ecall:
        return Program(name, words)
    at = words.index(0x73)
    p = Program(name, words[:at] + [0x6F] + words[at + 1:], end=at * 4)
    return p


def test_ha9(cx):
    core = cx.core(HALT)
    p = Program("FENCE, then ECALL", assemble("""
        lui  x31, 1
        addi x1, x0, 1
        fence
        addi x2, x1, 1
        sw   x2, 0(x31)
        ecall
        sw   x1, 4(x31)
        addi x3, x0, 3
        jal  x0, -8
    """))
    progs = [p] + [compiled(name[0].upper() + name[1:], words) for name, words in programs.PROGRAMS.items()]
    for p in progs:
        retired = core.run(p, max_cycles=len(p.trace) * 8 + 100, extra=12)
        for cycle in range(RESET_CYCLES, len(core.trace)):
            want = int(cycle > retired[-1] + RESET_CYCLES)
            got = core.trace[cycle]["halted"]
            if got != want and not (got == 1 and cycle == retired[-1] + RESET_CYCLES):
                got = "x (unknown)" if got is None else got
                core.fail(f"{p.name}: at cycle {cycle}, expected `halted` to be {want} ({'the ecall has retired' if want else 'no ecall has retired yet'}), got {got}",
                          cycle=cycle, window=20, signals=core._signals())
        result = f", result: {sext(p.regs[10], 32) if p.regs[10] < 1 << 20 else hex32(p.regs[10])}" if p is not progs[0] else ""
        cx.log.success(f"✓ {p.name} ({len(p.trace):,} instructions{result})")


# ---------------------------------------------------------------- hello world


def decode_uart(levels, d, start_at):
    """Decodes a sampled line like a receiver would. Returns [(byte, start_cycle, stop_ok)]."""
    frames, i = [], start_at
    while i < len(levels):
        if levels[i - 1] == 1 and levels[i] == 0:
            if i + 9 * d + d // 2 >= len(levels):
                break
            middles = [levels[i + k * d + d // 2] for k in range(10)]
            if middles[0] != 0:
                i += 1
                continue
            frames.append((sum((bit or 0) << k for k, bit in enumerate(middles[1:9])), i, middles[9] == 1))
            i += 9 * d + d // 2 + 1
        else:
            i += 1
    return frames


FIRMWARE = """
        lui   x5, 0x10000          # the UART
        addi  x6, x0, message
        addi  x9, x0, 0            # a checksum
        next: lbu x7, 0(x6)
        beq   x7, x0, done
        wait: lw x8, 4(x5)
        andi  x8, x8, 1
        beq   x8, x0, wait
        sb    x7, 0(x5)
        add   x9, x9, x7
        addi  x6, x6, 1
        jal   x0, next
        done: lui x10, 1
        sw    x9, 0(x10)
        lw    x11, 0(x10)
        sw    x11, 4(x10)
        halt: jal x0, halt
        message:
"""


def test_hw1(cx):
    name = cx.rng.choice(["world", "RISC-V", "silicon", "OpenCrafters", "transistors"])
    text = f"Hello, {name}!\n"
    raw = text.encode() + b"\0" * (4 - len(text) % 4)
    code = assemble(FIRMWARE.rstrip() + "".join(f"\n.word {int.from_bytes(raw[i:i + 4], 'little')}" for i in range(0, len(raw), 4)))
    d = cx.rng.randint(4, 9)
    cx.log.info(f"Running a program that prints {text!r} on the UART, with divisor = {d}")
    core = cx.core(SOC, "soc")
    core.execute(code, len(text) * (12 * d + 80) + 300, divisor=d)
    first, signals = RESET_CYCLES, ["tx", "imem_addr", "dmem_addr", "dmem_wmask", "dmem_wdata"]
    ram_writes = []
    for cycle in range(first, len(core.trace)):
        row = core.trace[cycle]
        if row["tx"] is None:
            core.fail(f"`tx` is x (unknown) at cycle {cycle}: is every register that drives it reset?", cycle=cycle, window=20, signals=signals)
        if row["dmem_wmask"] is None:
            core.fail(f"`dmem_wmask` is x (unknown) at cycle {cycle}", cycle=cycle, window=20, signals=signals)
        if row["dmem_wmask"]:
            if row["dmem_addr"] is None or row["dmem_addr"] >> 28:
                core.fail(f"A write to the UART (address {hex32(row['dmem_addr'])}) also reaches the memory at cycle {cycle}: "
                          f"`dmem_wmask` must be 0 for device addresses", cycle=cycle, window=20, signals=signals)
            ram_writes.append((row["dmem_addr"], row["dmem_wdata"], cycle))
    levels = [row["tx"] for row in core.trace]
    frames = decode_uart(levels, d, first + 1)
    got = "".join(chr(b) if ok else "\ufffd" for b, _, ok in frames)
    if got != text:
        if not frames:
            core.fail(f"Nothing was sent on `tx` in {len(levels)} cycles: does the program get past its wait loop (`lw` from 0x10000004, bit 0 is 1 when the "
                      f"UART is ready)?", cycle=min(60, len(levels) - 1), window=20, signals=signals)
        good = next((i for i, (a, b) in enumerate(zip(got, text)) if a != b), min(len(got), len(text)))
        at = frames[min(good, len(frames) - 1)][1]
        core.fail(f"Expected {text!r} on `tx`, decoded {got!r}", cycle=at + 10 * d, window=12 * d, signals=signals)
    checksum = sum(text.encode())
    if [(a, w) for a, w, _ in ram_writes] != [(0x1000, checksum), (0x1004, checksum)]:
        seen = ", ".join(f"{hex32(w)} to {hex32(a)}" for a, w, _ in ram_writes) or "nothing"
        core.fail(f"After printing, the program writes {hex32(checksum)} to memory at 0x00001000, reads it back and writes it to 0x00001004. Saw: {seen}",
                  cycle=ram_writes[-1][2] if ram_writes else frames[-1][1] + 10 * d, window=20, signals=signals)
    cx.log.success(f"✓ Received {got!r}")


# ---------------------------------------------------------------- pipelined CPU


def pipeline_hint(expected, i):
    """Points at a likely data hazard: a source register written by a recent instruction."""
    r = expected[i]
    for back in range(1, 4):
        if i - back < 0:
            break
        p = expected[i - back]
        if p.rd and p.rd in r.sources():
            where = {1: "the previous instruction", 2: "2 instructions earlier", 3: "3 instructions earlier"}[back]
            return f"    x{p.rd} was written {'by ' + where if back == 1 else where} (`{p.text()}`): did this instruction get the new value?"
        if p.redirects:
            return (f"    `{p.text()}` at pc 0x{p.pc:08x} just changed the pc: "
                    "were the instructions fetched after it discarded?")
    return None


def load_use(expected, i):
    p = expected[i - 1] if i else None
    return int(bool(p and p.load_addr is not None and p.rd and p.rd in expected[i].sources()))


def bubbles_allowed(expected, mispredicted=None):
    """Bubbles allowed before each instruction retires."""
    out = []
    for i in range(len(expected)):
        lost = load_use(expected, i)
        if i and (expected[i - 1].redirects if mispredicted is None else mispredicted[i - 1]):
            lost += 2
        out.append(lost)
    return out


def predict(expected):
    """Which instructions a branch_predictor (updated right away) mispredicts."""
    table, out = {}, []
    for r in expected:
        wrong = False
        if r.op in (0x63, 0x6F, 0x67):
            index = r.pc >> 2 & 63
            entry = table.get(index)
            hit = entry and entry[0] == r.pc
            guess = entry[1] if hit and entry[2] >= 2 else (r.pc + 4) & M32
            wrong = guess != r.next_pc
            taken = r.op != 0x63 or r.redirects
            update_predictor(table, r.pc, taken, r.next_pc)
        out.append(wrong)
    return out


def update_predictor(table, pc, taken, target):
    index = pc >> 2 & 63
    entry = table.get(index)
    if entry and entry[0] == pc:
        entry[2] = min(3, entry[2] + 1) if taken else max(0, entry[2] - 1)
        if taken:
            entry[1] = target
    elif taken:
        table[index] = [pc, target, 2]


def run_pipelined(cx, core, program, allowed, slack=0.02):
    """Runs a program and checks how many cycles it took. Returns (cycles, budget)."""
    n = len(program.trace)
    retired = core.run(program, max_cycles=n * 8 + 100, hint=pipeline_hint)
    if retired[0] < 4:
        core.fail(f"{program.name}: the first instruction was fetched in cycle {RESET_CYCLES} and retired in cycle {retired[0] + RESET_CYCLES}. "
                  "In a five-stage pipeline it retires four cycles after it's fetched", cycle=retired[0] + RESET_CYCLES, window=20, signals=core._signals())
    cycles = retired[-1] + 1
    budget = n + 4 + sum(allowed) + 2 + int(slack * n)
    if cycles > budget:
        gaps = [b - a - 1 for a, b in zip([retired[0] - 1] + retired, retired)]
        i = next(i for i in range(n) if gaps[i] > allowed[i])
        before = f", after `{program.trace[i - 1].text()}`" if i else ""
        core.fail(f"{program.name}: {n:,} instructions took {cycles:,} cycles, but should take at most {budget:,}. The first avoidable delay: "
                  f"`{program.trace[i].text()}` at pc 0x{program.trace[i].pc:08x}{before}, retired after {gaps[i]} bubble(s) (at most {allowed[i]} expected)",
                  cycle=retired[i] + RESET_CYCLES, window=20, signals=core._signals(), context=core._listing(program.trace, i))
    return cycles, budget


def pipelined_all(cx, progs, allowed=bubbles_allowed):
    core = cx.core(STORE, "cpu_pipelined")
    for p in progs:
        cycles, _ = run_pipelined(cx, core, p, allowed(p.trace))
        cx.log.success(f"✓ {p.name} ({len(p.trace):,} instructions in {cycles:,} cycles)")


def test_pl1(cx):
    progs = [Program("Independent instructions", assemble([f"addi x{n}, x0, {n * 3}" for n in range(1, 25)]))]
    g = Gen(cx, distance=3).init()
    for _ in range(150):
        g.alu()
    progs.append(g.program("ALU instructions, at least 3 apart from their operands"))
    g = Gen(cx, distance=3).init()
    for _ in range(40):
        for f in (g.store, g.load, g.alu, g.load, g.store):
            f()
    progs.append(g.program("Loads and stores, at least 3 apart from their operands"))
    pipelined_all(cx, progs)


def test_fw2(cx):
    progs = [
        Program("Operands from the previous instruction", assemble(["addi x1, x0, 1"] + ["add x1, x1, x1", "addi x1, x1, 3"] * 6)),
        Program("Operands from 2 and 3 instructions earlier", assemble("""
            addi x1, x0, 100
            addi x2, x0, 7
            nop
            sub  x3, x1, x2
            sub  x4, x2, x1
            addi x5, x0, 9
            nop
            nop
            sub  x6, x5, x1
        """)),
        Program("The newest value wins, and x0 is never forwarded", assemble("""
            addi x1, x0, 1
            addi x1, x0, 2
            addi x1, x0, 3
            add  x2, x1, x1
            addi x0, x2, 5
            add  x3, x0, x0
            add  x4, x0, x3
        """)),
    ]
    g = Gen(cx, dense=True).init()
    for _ in range(80):
        g.alu()
        g.store()
        g.alu()
        g.load(use_after=False)
        g.alu()
    progs.append(g.program("A random program with dependencies"))
    pipelined_all(cx, progs)


def test_ls3(cx):
    data = [cx.rng.getrandbits(32) for _ in range(32)]
    head = ["lui x31, 1", "nop", "nop", "nop"]
    progs = [
        Program("Using a loaded value right away", assemble(head + """
            lw   x1, 0(x31)
            addi x2, x1, 1
            lw   x3, 4(x31)
            add  x4, x2, x3
            lw   x5, 8(x31)
            sw   x5, 12(x31)
            lw   x6, 12(x31)
        """.split("\n")), data=data, data_at=DATA),
        Program("Following pointers", assemble(head + ["lw x31, 0(x31)"] * 4 + ["addi x1, x31, 1"]),
                data=[DATA + 16, 0, DATA + 4, 0, DATA + 8, 0], data_at=DATA)]
    # The bits of rs1/rs2 exist in every format: only stall for real source registers.
    lines = list(head)
    for n in range(1, 13):
        lines += [f"lw x{n}, 0(x31)", f"lui x{20 + n % 4}, {n << 3 | n << 8}", f"lw x{n}, 4(x31)", f"addi x20, x0, {n}"]
    progs.append(Program("Loads followed by instructions that don't use the value", assemble(lines), data=data, data_at=DATA))
    g = Gen(cx, dense=True).init()
    for _ in range(80):
        for f in cx.rng.sample([g.load, g.alu, g.store, g.load, g.alu], 5):
            f()
    progs.append(g.program("A random program with loads"))
    core = cx.core(STORE, "cpu_pipelined")
    for p in progs:
        cycles, _ = run_pipelined(cx, core, p, bubbles_allowed(p.trace), slack=0)
        cx.log.success(f"✓ {p.name} ({len(p.trace):,} instructions in {cycles:,} cycles)")


def test_fl4(cx):
    progs = [
        Program("Taken branches skip the next instructions", assemble("""
            lui  x31, 1
            addi x1, x0, 1
            beq  x1, x1, a
            addi x1, x0, 99
            sw   x1, 0(x31)
            addi x1, x0, 98
            a: bne x1, x1, b
            addi x2, x1, 1
            b: jal x3, c
            sw   x3, 4(x31)
            addi x2, x0, 97
            c: add x4, x2, x3
        """)),
        Program("Jumps, calls and returns", assemble(CALLS.format(n=cx.rng.randint(5, 50)))),
    ]
    g = Gen(cx, dense=True).init()
    g.loop(4, [g.load, g.branch, g.alu, g.jump, g.store, lambda: g.branch(g.store)] * 4)
    progs.append(g.program("A random program with branches and jumps"))
    progs += [compiled(name[0].upper() + name[1:], words, ecall=False) for name, words in programs.PROGRAMS.items()]
    pipelined_all(cx, progs)


def test_bp5(cx):
    s = cx.sim("branch_predictor")
    s.reset()
    rng, table = cx.rng, {}
    base = rng.randrange(0, 0x4000, 256)
    pcs = [base + 4 * k for k in (0, 1, 7, 63)] + [base + 256, base + 0x10000, base + 256 + 28]
    exp = {"predict_taken": [None] * s.cycle, "predict_target": [None] * s.cycle}

    def step(pc, update=None):
        entry = table.get(pc >> 2 & 63)
        hit = entry is not None and entry[0] == pc
        taken = int(bool(hit and entry[2] >= 2))
        exp["predict_taken"].append(taken)
        exp["predict_target"].append(entry[1] if taken else None)
        values = {"update_valid": 0, "update_pc": rng.choice(pcs), "update_taken": rng.randint(0, 1), "update_target": rng.getrandbits(30) << 2}
        if update:
            values.update(update_valid=1, update_pc=update[0], update_taken=int(update[1]), update_target=update[2])
        out = s.step(rst=0, pc=pc, **values)
        state = f"its counter is {entry[2]}" if hit else "it has no entry in the table"
        if out["predict_taken"] != taken:
            got = "x (unknown)" if out["predict_taken"] is None else out["predict_taken"]
            s.fail(f"At cycle {s.cycle - 1}, expected `predict_taken` to be {taken} for pc {hex32(pc)} ({state}), got {got}", expected=exp, window=14)
        if taken and out["predict_target"] != entry[1]:
            s.fail(f"At cycle {s.cycle - 1}, expected `predict_target` to be {hex32(entry[1])} for pc {hex32(pc)}, got {hex32(out['predict_target'])}",
                   expected=exp, window=14)
        if update:
            update_predictor(table, *update)

    for pc in pcs:
        step(pc)
    cx.log.success("✓ Predicts not taken before it has seen a branch")
    pc, target = pcs[0], 0x1230
    for taken in (0, 1, 1, 1, 0, 1, 0, 0, 0, 0, 1, 1, 1):
        step(pc, (pc, taken, target))
        step(pc)
    cx.log.success("✓ The 2-bit counter counts up and down, and saturates")
    step(pc, (pcs[4], 0, 0x2000))
    step(pc)
    step(pc, (pcs[4], 1, 0x2000))
    step(pc)
    step(pcs[4])
    cx.log.success("✓ Two branches that share an entry aren't mixed up")
    for _ in range(600):
        update = (rng.choice(pcs), rng.random() < 0.6, rng.choice([0x1230, 0x2000, rng.getrandbits(30) << 2]))
        step(rng.choice(pcs), update if rng.random() < 0.7 else None)
    cx.log.success("✓ Random lookups and updates")
    s.step(rst=1)
    table.clear()
    for k in ("predict_taken", "predict_target"):
        exp[k].append(None)
    for pc in pcs:
        step(pc)
    cx.log.success("✓ A reset empties the table")


NESTED = """
        addi x1, x0, 30
        addi x5, x0, 0
        outer: addi x2, x0, 12
        inner: addi x5, x5, 1
        xori x6, x5, 0x55
        addi x2, x2, -1
        bne  x2, x0, inner
        addi x1, x1, -1
        bne  x1, x0, outer
"""


def test_cp6(cx):
    core = cx.core(STORE, "cpu_pipelined")
    progs = [Program("Nested loops", assemble(NESTED))]
    progs += [compiled(name[0].upper() + name[1:], words, ecall=False) for name, words in programs.PROGRAMS.items()]
    g = Gen(cx, dense=True).init()
    g.loop(12, [g.load, g.branch, g.alu, g.jump, g.store] * 3)
    progs.append(g.program("A random loop"))
    cx.log.info(f"{'Benchmark':<28}{'Instructions':>13}{'Cycles':>9}{'CPI':>7}{'Budget':>9}")
    for p in progs:
        n = len(p.trace)
        cycles, budget = run_pipelined(cx, core, p, bubbles_allowed(p.trace, predict(p.trace)), slack=0.02)
        cx.log.success(f"✓ {p.name:<26}{n:>13,}{cycles:>9,}{cycles / n:>7.2f}{budget:>9,}")


STAGES = {
    "al1": test_al1, "rf2": test_rf2, "im3": test_im3, "fe4": test_fe4, "br5": test_br5, "jp6": test_jp6,
    "ld7": test_ld7, "st8": test_st8, "ha9": test_ha9, "hw1": test_hw1,
    "pl1": test_pl1, "fw2": test_fw2, "ls3": test_ls3, "fl4": test_fl4, "bp5": test_bp5, "cp6": test_cp6,
}


def main():
    repo = os.environ.get("CODECRAFTERS_REPOSITORY_DIR")
    cases = json.loads(os.environ.get("CODECRAFTERS_TEST_CASES_JSON", "[]"))
    if not repo or not cases:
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
        cx = Ctx(log, repo, rng)
        try:
            test(cx)
        except TestFailed as e:
            log.error(str(e))
            for line in e.context.split("\n") if e.context else []:
                log.plain(line)
            text = [line for line in e.details.split("\n") if line and not line.startswith("\x1b]7777")]
            waves = [line for line in e.details.split("\n") if line.startswith("\x1b]7777")]
            # The text waveform is for terminals: OSC 7778 asks the web UI to
            # hide it, since it draws the graphical one (OSC 7777) instead.
            print("\x1b]7778;hide\x07", end="", flush=True)
            for line in text:
                log.plain(line)
            print("\x1b]7778;show\x07", end="", flush=True)
            for line in waves:
                print(line, flush=True)
            log.error("Test failed")
            return 1
        finally:
            cx.close()
        log.success("Test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
