#!/usr/bin/env python3
"""Tester for "Build your own UART".

Implements the CodeCrafters tester protocol: reads CODECRAFTERS_REPOSITORY_DIR
and CODECRAFTERS_TEST_CASES_JSON, runs the listed stages in order, stops at
the first failure and exits non-zero if any stage failed.

Every stage simulates one module of the player's design cycle by cycle (see
sim.py) and compares it with a reference model. Failures show a waveform.
"""

import glob
import json
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sim import Logger, Simulation, TestFailed  # noqa: E402

# Ports of every module. Outputs are listed in the order a Spade entity must
# return them (as a struct or tuple); later stages may append outputs.
MODULES = {
    "majority": ([("a", 1), ("b", 1), ("c", 1)], [("y", 1)]),
    "counter": ([("rst", 1), ("en", 1)], [("count", 8)]),
    "tick_gen": ([("rst", 1), ("divisor", 16)], [("tick", 1)]),
    "edge_detect": ([("rst", 1), ("signal", 1)], [("rise", 1)]),
    "shift_in": ([("rst", 1), ("bit_in", 1), ("shift", 1)], [("data", 8)]),
    "uart_tx": ([("rst", 1), ("divisor", 16), ("data", 8), ("valid", 1)], [("tx", 1), ("ready", 1)]),
    "uart_rx": ([("rst", 1), ("divisor", 16), ("rx", 1)], [("data", 8), ("valid", 1), ("error", 1)]),
    "fifo": ([("rst", 1), ("push", 1), ("push_data", 8), ("pop", 1)], [("pop_data", 8), ("empty", 1), ("full", 1), ("count", 5)]),
    "echo": ([("rst", 1), ("divisor", 16), ("rx", 1)], [("tx", 1)]),
}


class Ctx:
    def __init__(self, log, repo, rng):
        self.log, self.repo, self.rng = log, repo, rng
        self.sims = []

    def sim(self, module, outputs=None):
        inputs, all_outputs = MODULES[module]
        outs = all_outputs if outputs is None else [o for o in all_outputs if o[0] in outputs]
        lint(self.log, self.repo, module)
        s = Simulation(self.log, self.repo, module, inputs, outs, all_outputs)
        self.sims.append(s)
        return s

    def close(self):
        for s in self.sims:
            s.close()


def lint(log, repo, module):
    """Runs Verilator's linter on hand-written SystemVerilog, if available."""
    sources = sorted(glob.glob(os.path.join(repo, "src/**/*.sv"), recursive=True))
    if not sources or getattr(lint, "done", None) == module:
        return
    lint.done = module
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


# ---------------------------------------------------------------- base stages


def check(sim, signal, got, want, what=""):
    if got != want:
        g = "x (unknown)" if got is None else got
        sim.fail(f"At cycle {sim.cycle - 1}, expected `{signal}` to be {want}, got {g}{what}",
                 expected={signal: [None] * (sim.cycle - 1) + [want]})


def test_gt1(cx):
    s = cx.sim("majority")
    combos = [(a, b, c) for a in (0, 1) for b in (0, 1) for c in (0, 1)] * 3
    cx.rng.shuffle(combos)
    for a, b, c in combos:
        out = s.step(a=a, b=b, c=c)
        check(s, "y", out["y"], int(a + b + c >= 2), f" for a={a}, b={b}, c={c}")
    cx.log.success(f"✓ All {len(combos)} input combinations give the right output")


def test_ct2(cx):
    s = cx.sim("counter")
    s.reset()
    model = 0
    for i in range(700):
        if i in (350, 351):  # a reset in the middle
            s.step(rst=1, en=1)
            model = 0
            continue
        en = 1 if cx.rng.random() < 0.85 else 0
        out = s.step(rst=0, en=en)
        check(s, "count", out["count"], model, " (count must hold its value unless en is 1, and wrap from 255 to 0)")
        if en:
            model = (model + 1) & 0xFF
    cx.log.success("✓ The counter counts, holds, wraps around and resets")


def test_tk3(cx):
    divisors = [2, 3, cx.rng.randint(4, 9), cx.rng.randint(10, 40)]
    for d in divisors:
        cx.log.info(f"Testing divisor = {d}")
        s = cx.sim("tick_gen")
        s.reset(divisor=d)
        ticks = []
        for _ in range(d * 12):
            out = s.step(rst=0, divisor=d)
            if out["tick"] is None:
                s.fail("`tick` is x (unknown): is your counter reset?")
            if out["tick"]:
                ticks.append(s.cycle - 1)
        if len(ticks) < 10:
            s.fail(f"Expected a tick every {d} cycles, but only saw {len(ticks)} ticks in {d * 12} cycles")
        if ticks[0] > 2 + d:
            s.fail(f"Expected the first tick within {d} cycles of reset, got it at cycle {ticks[0]}", cycle=ticks[0])
        for a, b in zip(ticks, ticks[1:]):
            if b - a != d:
                s.fail(f"Expected ticks exactly {d} cycles apart, got ticks at cycles {a} and {b} ({b - a} apart)", cycle=b)
        s.close()
        cx.sims.remove(s)
    cx.log.success("✓ Ticks are one cycle long and exactly `divisor` cycles apart")


def test_ed4(cx):
    s = cx.sim("edge_detect")
    s.reset(signal=0)
    prev, level, expected = 0, 0, [None] * s.cycle
    for _ in range(300):
        if cx.rng.random() < 0.3:
            level ^= 1
        out = s.step(rst=0, signal=level)
        want = int(level and not prev)
        expected.append(want)
        if out["rise"] != want:
            g = "x (unknown)" if out["rise"] is None else out["rise"]
            s.fail(f"At cycle {s.cycle - 1}, expected `rise` to be {want}, got {g} "
                   f"(signal is {level} now and was {prev} in the previous cycle)", expected={"rise": expected})
        prev = level
    cx.log.success("✓ Rising edges are detected, and only rising edges")


def test_sh5(cx):
    s = cx.sim("shift_in")
    s.reset()
    model, expected = 0, [None] * s.cycle
    for _ in range(300):
        shift = 1 if cx.rng.random() < 0.6 else 0
        bit = cx.rng.randint(0, 1)
        out = s.step(rst=0, bit_in=bit, shift=shift)
        expected.append(model)
        if out["data"] != model:
            g = "x (unknown)" if out["data"] is None else f"0x{out['data']:02x}"
            s.fail(f"At cycle {s.cycle - 1}, expected `data` to be 0x{model:02x}, got {g}", expected={"data": expected})
        if shift:
            model = (bit << 7) | (model >> 1)
    cx.log.success("✓ Bits shift in from the top, and the register holds when `shift` is 0")


# ---------------------------------------------------------------- UART


def frame_bits(byte, stop=1):
    """Line levels of one UART frame: start bit, 8 data bits LSB first, stop bit."""
    return [0] + [(byte >> i) & 1 for i in range(8)] + [stop]


def decode_uart(levels, d, start_at=0):
    """Decodes a sampled line like a receiver would. Returns [(byte, start_cycle, stop_ok)]."""
    frames, i = [], max(1, start_at)
    while i < len(levels):
        if levels[i - 1] == 1 and levels[i] == 0:
            mid = lambda k: i + k * d + d // 2  # noqa: E731
            if mid(9) >= len(levels):
                break
            if levels[mid(0)] != 0:
                i += 1
                continue
            byte = sum((levels[mid(1 + b)] or 0) << b for b in range(8))
            frames.append((byte, i, levels[mid(9)] == 1))
            i = mid(9) + 1
        else:
            i += 1
    return frames


def test_tx6(cx):
    for d in (4, cx.rng.randint(5, 12)):
        cx.log.info(f"Sending bytes with divisor = {d} (cycles per bit)")
        s = cx.sim("uart_tx")
        s.reset(divisor=d)
        payload = [cx.rng.randint(0, 255) for _ in range(6)] + [0x00, 0xFF, 0x55]
        pending, accepted_at, levels, gap = list(payload), [], [1] * s.cycle, 0
        limit = len(payload) * (12 * d + 10) + 50
        while (pending or len(accepted_at) < len(payload)) and s.cycle < limit:
            valid = 1 if pending and gap == 0 else 0
            data = pending[0] if pending else 0
            out = s.step(rst=0, divisor=d, data=data, valid=valid)
            if out["tx"] is None or out["ready"] is None:
                s.fail("`tx` or `ready` is x (unknown): are your registers reset?")
            levels.append(out["tx"])
            if valid and out["ready"]:
                accepted_at.append(s.cycle - 1)
                pending.pop(0)
                gap = cx.rng.choice([0, 0, 1, d * 3])
            elif gap:
                gap -= 1
        if pending:
            s.fail(f"`ready` stayed low: only {len(payload) - len(pending)} of {len(payload)} bytes were accepted")
        for _ in range(12 * d):
            levels.append(s.step(rst=0, divisor=d, valid=0)["tx"])
        if any(v == 0 for v in levels[2:accepted_at[0]]):
            s.fail("`tx` must stay high (idle) until the first byte is sent", cycle=levels.index(0, 2))
        frames = decode_uart(levels, d, start_at=2)
        for k, want in enumerate(payload):
            if k >= len(frames):
                s.fail(f"Expected {len(payload)} frames on `tx`, decoded only {len(frames)}", signals=["valid", "data", "ready", "tx"])
            got, start, stop_ok = frames[k]
            ideal = [None] * start + [b for b in frame_bits(want) for _ in range(d)]
            if got != want or not stop_ok:
                problem = f"decoded 0x{got:02x}" if got != want else "the stop bit wasn't 1"
                s.fail(f"Frame {k + 1} should carry 0x{want:02x}, but {problem} (sampling each bit in its middle, {d} cycles per bit)",
                       cycle=start + 10 * d - 1, expected={"tx": ideal}, signals=["valid", "data", "ready", "tx"], window=12 * d)
            if start < accepted_at[k]:
                s.fail(f"Frame {k + 1} started before its byte was accepted", cycle=start)
        cx.log.success(f"✓ Decoded all {len(payload)} bytes from `tx`")
        s.close()
        cx.sims.remove(s)


def rx_test(cx, with_errors):
    outputs = ["data", "valid", "error"] if with_errors else ["data", "valid"]
    for d in (4, cx.rng.randint(5, 12)):
        cx.log.info(f"Receiving bytes with divisor = {d} (cycles per bit)" + (", some with a bad stop bit" if with_errors else ""))
        s = cx.sim("uart_rx", outputs)
        s.reset(divisor=d, rx=1)
        frames, line = [], []
        line += [1] * (2 * d)
        for k in range(10):
            byte = cx.rng.randint(0, 255)
            bad = with_errors and k in (3, 7)
            start = s.cycle + len(line)
            line += [lvl for lvl in frame_bits(byte, stop=0 if bad else 1) for _ in range(d)]
            frames.append((byte, start, bad))
            line += [1] * (cx.rng.choice([0, 1, d, 3 * d]) if not bad else 2 * d)
        line += [1] * (3 * d)
        events = []
        for level in line:
            out = s.step(rst=0, divisor=d, rx=level)
            for sig in outputs[1:]:
                if out[sig] is None:
                    s.fail(f"`{sig}` is x (unknown): are your registers reset?")
            if out["valid"] or (with_errors and out["error"]):
                events.append((s.cycle - 1, out))
        it = iter(events)
        for k, (byte, start, bad) in enumerate(frames):
            kind = "error" if bad else "valid"
            lo, hi = start + int(8.5 * d), start + 10 * d + d // 2 + 1
            ev = next(it, None)
            expected = [None] * len(s.trace)
            for c in range(lo, min(hi, len(expected))):
                expected[c] = None
            if ev is None:
                s.fail(f"Expected `{kind}` for frame {k + 1} (0x{byte:02x}{', bad stop bit' if bad else ''}) between cycles {lo} and {hi}, but it never came",
                       cycle=min(hi, len(s.trace) - 1), signals=["rx"] + outputs, window=12 * d)
            cycle, out = ev
            if not lo <= cycle <= hi:
                s.fail(f"Expected `{kind}` for frame {k + 1} between cycles {lo} and {hi} (after the last data bit, by the end of the stop bit), got a pulse at cycle {cycle}",
                       cycle=cycle, signals=["rx"] + outputs, window=12 * d)
            if bad:
                if not out.get("error") or out["valid"]:
                    s.fail(f"Frame {k + 1} has a stop bit of 0: expected `error` (and not `valid`) at cycle {cycle}",
                           cycle=cycle, signals=["rx"] + outputs, window=12 * d)
            else:
                if with_errors and out.get("error"):
                    s.fail(f"Frame {k + 1} is valid, but `error` is 1 at cycle {cycle}", cycle=cycle, signals=["rx"] + outputs, window=12 * d)
                if out["data"] != byte:
                    s.fail(f"Frame {k + 1}: expected data 0x{byte:02x} when `valid` is 1, got 0x{out['data']:02x}",
                           cycle=cycle, signals=["rx"] + outputs, window=12 * d)
            if s.trace[cycle + 1].get("valid") if cycle + 1 < len(s.trace) else False:
                s.fail("`valid` must be high for exactly one cycle per byte", cycle=cycle + 1, signals=["rx"] + outputs, window=12 * d)
        extra = next(it, None)
        if extra:
            s.fail(f"Received an unexpected `valid`{'/`error`' if with_errors else ''} pulse at cycle {extra[0]}", cycle=extra[0], signals=["rx"] + outputs, window=12 * d)
        cx.log.success(f"✓ Received all {len(frames)} frames" + (", including framing errors" if with_errors else ""))
        s.close()
        cx.sims.remove(s)


def test_rx7(cx):
    rx_test(cx, with_errors=False)


def test_fe8(cx):
    rx_test(cx, with_errors=True)


def test_ff9(cx):
    s = cx.sim("fifo")
    s.reset()
    model, exp = [], {k: [None] * s.cycle for k in ("pop_data", "empty", "full", "count")}
    for i in range(600):
        phase = (i // 100) % 3  # mostly pushing, mostly popping, mixed
        p_push = (0.8, 0.2, 0.5)[phase]
        push = int(cx.rng.random() < p_push)
        pop = int(cx.rng.random() < 1 - p_push)
        data = cx.rng.randint(0, 255)
        out = s.step(rst=0, push=push, push_data=data, pop=pop)
        want = {"empty": int(not model), "full": int(len(model) == 16), "count": len(model), "pop_data": model[0] if model else None}
        for k in exp:
            exp[k].append(want[k])
        for k in ("empty", "full", "count", "pop_data"):
            if want[k] is not None and out[k] != want[k]:
                g = "x (unknown)" if out[k] is None else out[k]
                s.fail(f"At cycle {s.cycle - 1}, expected `{k}` to be {want[k]}, got {g} (the FIFO holds {len(model)} entries)", expected=exp)
        popped = pop and model
        if popped:
            model.pop(0)
        if push and len(model) + (1 if popped else 0) < 16:
            model.append(data)
    cx.log.success("✓ The FIFO keeps order, and reports empty, full and count correctly")


def test_ec1(cx):
    d = cx.rng.randint(4, 8)
    text = "".join(cx.rng.choice("abcdefghijklmnopqrstuvwxyzABC0123 !?") for _ in range(cx.rng.randint(14, 22)))
    want = text.upper()
    cx.log.info(f"Sending {text!r} back-to-back with divisor = {d}; expecting {want!r} back")
    s = cx.sim("echo")
    s.reset(divisor=d, rx=1)
    line = [1] * (2 * d)
    for ch in text:
        line += [lvl for lvl in frame_bits(ord(ch)) for _ in range(d)]
    line += [1] * (len(text) * 12 * d + 40 * d)
    levels = [1] * s.cycle
    for level in line:
        out = s.step(rst=0, divisor=d, rx=level)
        levels.append(out["tx"])
    frames = decode_uart([1 if v is None else v for v in levels], d, start_at=2)
    got = "".join(chr(b) for b, _, _ in frames)
    if got != want:
        s.fail(f"Expected {want!r} back on `tx`, decoded {got!r}", cycle=frames[min(len(frames), len(want)) - 1][1] + 10 * d if frames else None,
               signals=["rx", "tx"], window=60 * d)
    cx.log.success(f"✓ Received {got!r}")


STAGES = {
    "gt1": test_gt1, "ct2": test_ct2, "tk3": test_tk3, "ed4": test_ed4, "sh5": test_sh5,
    "tx6": test_tx6, "rx7": test_rx7, "fe8": test_fe8, "ff9": test_ff9, "ec1": test_ec1,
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
