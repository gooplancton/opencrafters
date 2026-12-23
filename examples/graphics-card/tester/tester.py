#!/usr/bin/env python3
"""Tester for "Build your own graphics card".

Implements the CodeCrafters tester protocol: reads CODECRAFTERS_REPOSITORY_DIR
and CODECRAFTERS_TEST_CASES_JSON, runs the listed stages in order, stops at
the first failure and exits non-zero if any stage failed.

Small modules are simulated cycle by cycle (sim.py), whole pictures in one go
(batch.py). Results are compared with the models in model.py and shown as
waveforms (OSC 7777) or pictures (OSC 7779, see image.py).
"""

import glob
import json
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import art  # noqa: E402
from batch import Batch, Card  # noqa: E402
from font import FONT  # noqa: E402
from image import Image, difference, show  # noqa: E402
from model import (BAR_NAMES, BARS, CONTROL, FRAME, H_TOTAL, HEIGHT, LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP, WIDTH, Monitor, Pong,  # noqa: E402
                   box_after, encode, minimize, timing)
from sim import Logger, Simulation, TestFailed  # noqa: E402

RGB = [("r", 8), ("g", 8), ("b", 8)]
SYNC = [("hsync", 1), ("vsync", 1), ("visible", 1)]
XY = [("x", 10), ("y", 10)]
RESET = [("rst", 1)]
LINK = [("tmds", 3), ("tmds_clk", 1)]

# Inputs (except clk) and outputs of every module. Outputs are listed in the order a Spade
# unit must return them; a later stage may append some.
MODULES = {
    "video_timing": ([("rst", 1)], XY + SYNC),
    "color_bars": ([("x", 10)], RGB),
    "moving_box": (RESET + [("frame", 1)] + XY, [("hit", 1)]),
    "test_card": (RESET, RGB + SYNC),
    "tmds_minimize": ([("data", 8)], [("q", 9)]),
    "tmds_encoder": ([("rst", 1), ("visible", 1), ("control", 2), ("data", 8)], [("word", 10)]),
    "serializer": ([("rst", 1), ("word", 10)], [("serial", 1)]),
    "hdmi_tx": ([("clk_pixel", 1), ("clk_bit", 1), ("rst", 1)] + RGB + SYNC, LINK),
    "text_layer": (XY + [("char_code", 8), ("font_row", 8)], [("char_addr", 13), ("font_addr", 11), ("pixel", 1)]),
    "tile_layer": (XY + [("scroll_x", 10), ("scroll_y", 9), ("tile", 8), ("tile_row", 64)], [("map_addr", 11), ("tile_addr", 12), ("color", 4)]),
    "sprite_layer": (XY + [("sprites", 128), ("sprite_row", 64)], [("sprite_addr", 10), ("opaque", 1), ("color", 4)]),
    "pong": (RESET + [("frame", 1), ("buttons", 4)] + XY + [("font_row", 8)], [("font_addr", 11), ("pixel", 1)]),
    "graphics_card": ([("clk_pixel", 1), ("clk_bit", 1), ("rst", 1), ("buttons", 4), ("font_row", 8)], [("font_addr", 11)] + LINK),
}


class Ctx:
    def __init__(self, log, repo, rng):
        self.log, self.repo, self.rng = log, repo, rng
        self.sims = []

    def sim(self, module, outputs=None):
        """A simulation that's driven cycle by cycle. `outputs`: only the first few, if later stages add more."""
        lint(self.log, self.repo, module)
        inputs, all_outputs = MODULES[module]
        s = Simulation(self.log, self.repo, module, inputs, all_outputs[:outputs], all_outputs)
        self.sims.append(s)
        return s

    def batch(self, module, body, memories=None):
        """Runs a testbench to its end. Returns {output: [values]}."""
        lint(self.log, self.repo, module)
        s = Batch(self.log, self.repo, module, *MODULES[module], body, memories)
        self.sims.append(s)
        return dict(zip([n for n, _ in MODULES[module][1]], s.run()))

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
            ["verilator", "--lint-only", "-Wno-fatal", "-Wno-DECLFILENAME", "-Wno-MULTITOP", "-Wno-UNOPTFLAT", "--top-module", module, *sources],
            capture_output=True, text=True, cwd=repo, timeout=60,
        )
    except FileNotFoundError:
        return
    output = [line for line in (proc.stdout + proc.stderr).splitlines() if line.strip()]
    warnings = [line for line in output if line.startswith("%Warning")]
    if f"Specified --top-module '{module}' was not found" in proc.stderr:
        return  # the simulation explains this better
    if proc.returncode != 0:
        raise TestFailed("Verilator found errors in your design:\n" + "\n".join(output[:25]))
    if warnings:
        log.plain(f"Verilator lint: {len(warnings)} warning(s) (they don't fail the test, but they're often bugs):")
        for line in [line for line in output if not line.startswith("%Error: Exiting")][:12]:
            log.plain("  " + line)


lint.done = set()


def color(value):
    if value is None:
        return "unknown (x)"
    named = dict(zip(BARS, BAR_NAMES))
    return f"#{value:06x}" + (f" ({named[value]})" if value in named else "")


def rgb(samples):
    return [None if None in p else p[0] << 16 | p[1] << 8 | p[2] for p in zip(samples["r"], samples["g"], samples["b"])]


def check_image(title, expected, actual, position=lambda x, y: f"Pixel ({x}, {y})", hint=""):
    """Compares two images, and shows both if they differ."""
    wrong = [i for i, (e, a) in enumerate(zip(expected.pixels, actual.pixels)) if e is not None and e != a]
    if not wrong:
        return
    y, x = divmod(wrong[0], expected.width)
    failure = TestFailed(f"{position(x, y)} should be {color(expected.pixels[wrong[0]])}, but it's {color(actual.pixels[wrong[0]])}. "
                         f"{len(wrong):,} of {len(expected.pixels):,} pixels are wrong")
    failure.context = hint
    failure.details = show(title, [("Expected", expected), ("Yours", actual), ("Wrong pixels in red", difference(expected, actual))])
    raise failure


def picture(title, image, label="Your picture"):
    """Shows a correct picture, because it's nice to see what you've made."""
    print(show(title, [(label, image)]), flush=True)


# ---------------------------------------------------------------- a picture


def check_timing(cx, outputs):
    lint(cx.log, cx.repo, "video_timing")
    inputs, all_outputs = MODULES["video_timing"]
    # A reset in the middle of the picture must go back to the start.
    cx.log.plain("Running one picture and a bit more, then resetting in the middle of a line")
    first, second = FRAME + 2 * H_TOTAL + cx.rng.randrange(100, 700), 2 * H_TOTAL
    run = "in_rst = 1; repeat (2) begin #1; sample; tick; end in_rst = 0; repeat (%d) begin #1; sample; tick; end"
    s = Batch(cx.log, cx.repo, "video_timing", inputs, all_outputs[:outputs], [run % first, run % second], all_outputs=all_outputs)
    cx.sims.append(s)
    names = [n for n, _ in s.outputs]
    actual = list(zip(*s.run()))
    expected = []
    for n in (first, second):
        expected += [None] * 2 + [timing(i)[:outputs] for i in range(n)]
    for i, (want, got) in enumerate(zip(expected, actual)):
        if want is None or want == got:
            continue
        k = next(k for k in range(outputs) if want[k] != got[k])
        s.trace = [{"rst": int(e is None), **dict(zip(names, a))} for e, a in zip(expected, actual)]
        s.cycle = len(s.trace)
        value = "unknown (x): does it have a reset value?" if got[k] is None else str(got[k])
        s.fail(f"At position x={want[0]}, y={want[1]}, `{names[k]}` should be {want[k]}, not {value}", cycle=i, window=26,
               expected={n: [w[j] if w else None for w in expected] for j, n in enumerate(names)})


def test_sc1(cx):
    check_timing(cx, 2)
    cx.log.success("✓ x counts to 799 and y to 524, then both start again")
    cx.log.success("✓ rst goes back to the top left corner")


def test_sy2(cx):
    check_timing(cx, 5)
    cx.log.success("✓ hsync: 96 clocks low in every line")
    cx.log.success("✓ vsync: 2 lines low in every picture")
    cx.log.success("✓ visible: 640x480 pixels")
    cx.log.plain("With a 25.2 MHz clock, that's 60 pictures per second")


SCAN = ["for (j = 0; j < 480; j = j + 1) for (i = 0; i < 640; i = i + 1) begin", "  in_x = i; in_y = j; #1; sample; tick;", "end"]


def test_cb3(cx):
    out = cx.batch("color_bars", ["for (i = 0; i < 640; i = i + 1) begin in_x = i; #1; sample; end"])
    actual = Image(WIDTH, HEIGHT, rgb(out) * HEIGHT)
    expected = Image(WIDTH, HEIGHT, [BARS[x // 80] for x in range(WIDTH)] * HEIGHT)
    check_image("Color bars", expected, actual, lambda x, y: f"The pixels at x={x} (bar {x // 80 + 1} of 8)")
    cx.log.success("✓ Eight color bars, 80 pixels each")
    picture("Color bars", actual)


def box_image(frames):
    bx, by = box_after(frames)
    return [int(bx <= x < bx + 32 and by <= y < by + 32) for y in range(HEIGHT) for x in range(WIDTH)]


def test_bx4(cx):
    # Full pictures at a few moments, and only the box's surroundings at many more.
    checks = sorted({0, 1, 2, 151, 152, 153, 224, 225, 304, 305} | {cx.rng.randrange(3, 1200) for _ in range(30)})
    full = {0, 1, checks[-1]}
    body = ["in_rst = 1; tick; tick; in_rst = 0;"]
    windows, done = [], 0
    for frames in checks:
        body.append(f"repeat ({frames - done}) begin in_frame = 1; tick; in_frame = 0; tick; tick; end")
        done = frames
        bx, by = box_after(frames)
        x0, x1, y0, y1 = (0, 640, 0, 480) if frames in full else (max(0, bx - 12), min(640, bx + 44), max(0, by - 12), min(480, by + 44))
        windows.append((frames, x0, x1, y0, y1))
        body.append(f"for (j = {y0}; j < {y1}; j = j + 1) for (i = {x0}; i < {x1}; i = i + 1) begin in_x = i; in_y = j; #1; sample; tick; end")
    hits = iter(cx.batch("moving_box", body)["hit"])
    shade = {0: 0, 1: 0xFF8000, None: None}
    for frames, x0, x1, y0, y1 in windows:
        bx, by = box_after(frames)
        w, h = x1 - x0, y1 - y0
        actual = Image(w, h, [shade[next(hits)] for _ in range(w * h)])
        expected = Image(w, h, [0xFF8000 if bx <= x < bx + 32 and by <= y < by + 32 else 0 for y in range(y0, y1) for x in range(x0, x1)])
        area = "" if w == WIDTH else f" (x from {x0} to {x1 - 1}, y from {y0} to {y1 - 1})"
        check_image(f"After {frames} frames{area}", expected, actual, lambda x, y: f"After {frames} frame(s), pixel ({x + x0}, {y + y0})",
                    f"After {frames} frame(s), the box should cover x from {bx} to {bx + 31} and y from {by} to {by + 31}.")
    cx.log.success("✓ The box starts in the corner, and moves only when frame is 1")
    cx.log.success(f"✓ It's in the right place at {len(checks)} moments during {checks[-1]} frames")


def card_pixel(x, y, box):
    return 0xFF8000 if box[0] <= x < box[0] + 32 and box[1] <= y < box[1] + 32 else BARS[x // 80]


def check_video(title, visible, syncs, pixels, frame_pixel, words="clocks"):
    """Checks complete pictures, starting with the first visible pixel. Returns the last complete one.

    syncs: (hsync, vsync) or None where they can't be seen; frame_pixel(x, y, frame) gives the right color."""
    if not any(visible):
        raise TestFailed("There's no visible pixel at all")
    # Find the start through the end of the first line: right after a reset, the wires may still be empty.
    end = next((i for i in range(WIDTH, len(visible)) if visible[i - 1] and not visible[i]), None)
    if end is None:
        raise TestFailed("The first line of the picture never ends: there's no gap after 640 visible pixels")
    first = end - WIDTH
    if first > 40:
        raise TestFailed(f"After a reset, the picture should start at the top left corner, but the first visible pixel comes after {first} {words}")
    image = None
    for frame in range((len(visible) - first) // FRAME):
        start = first + frame * FRAME
        for n in range(FRAME):
            x, y, hsync, vsync, seen = timing(n)
            i = start + n
            if visible[i] != seen:
                raise TestFailed(f"Picture {frame + 1}, position x={x}, y={y}: {'expected a visible pixel, but the picture is blank' if seen else 'expected no pixel here, but one is visible'}")
            if syncs[i] is not None and syncs[i] != (hsync, vsync):
                raise TestFailed(f"Picture {frame + 1}, position x={x}, y={y}: expected hsync={hsync} and vsync={vsync}, but got hsync={syncs[i][0]} and vsync={syncs[i][1]}")
        rows = [range(start + y * H_TOTAL, start + y * H_TOTAL + WIDTH) for y in range(HEIGHT)]
        image = Image(WIDTH, HEIGHT, [pixels[i] for row in rows for i in row])
        expected = Image(WIDTH, HEIGHT, [frame_pixel(x, y, frame) for y in range(HEIGHT) for x in range(WIDTH)])
        check_image(f"{title}, picture {frame + 1}", expected, image, lambda x, y: f"Picture {frame + 1}: pixel ({x}, {y})")
    return image


def test_pt5(cx):
    frames = 2
    out = cx.batch("test_card", ["in_rst = 1; tick; tick; in_rst = 0;", f"repeat ({frames * FRAME + 50}) begin #1; sample; tick; end"])
    pixels = rgb(out)
    for name in ("visible", "hsync", "vsync"):
        if None in out[name]:
            raise TestFailed(f"`{name}` is unknown (x) in clock cycle {out[name].index(None)} after the reset. Is there a register without a reset value?")
    # Monitors measure black between the lines, so it matters there too.
    for i, (seen, p) in enumerate(zip(out["visible"], pixels)):
        if not seen and p != 0:
            raise TestFailed(f"r, g and b must be 0 while `visible` is 0, but in clock cycle {i} after the reset they're {color(p)}")
    boxes = [box_after(f) for f in range(frames)]
    image = check_video("Test card", out["visible"], list(zip(out["hsync"], out["vsync"])), pixels, lambda x, y, f: card_pixel(x, y, boxes[f]))
    cx.log.success("✓ The sync signals match the picture")
    cx.log.success(f"✓ {frames} pictures are correct, and the box moves between them")
    picture(f"Test card, picture {frames}", image)


# ---------------------------------------------------------------- the HDMI link


def test_tm6(cx):
    s = cx.sim("tmds_minimize")
    order = list(range(256))
    cx.rng.shuffle(order)
    for data in [0b00000000, 0b11111111, 0b01010101, 0b10101010, 0b00001111, 0b11110000] + order:
        q, want = s.step(data=data)["q"], minimize(data)
        if q != want:
            ones = data.bit_count()
            rule = "XNOR" if not want & 256 else "XOR"
            raise TestFailed(f"For data = {data:08b}, q should be {want:09b}, not {'unknown (x)' if q is None else f'{q:09b}'}\n"
                             f"The data has {ones} ones and data[0] is {data & 1}, so this byte uses {rule}")
    flips = lambda v: (v ^ v >> 1) & 127
    before = sum(flips(d).bit_count() for d in range(256)) / 256
    after = sum(flips(minimize(d) & 255).bit_count() for d in range(256)) / 256
    cx.log.success("✓ All 256 bytes are correct")
    cx.log.plain(f"Bit flips per byte: {before:.2f} on average before, {after:.2f} now, and never more than {max(flips(minimize(d) & 255).bit_count() for d in range(256))}")


def check_encoder(cx, sequence, what):
    """sequence: (rst, visible, control, data). The word appears one clock later."""
    s = cx.sim("tmds_encoder")
    balance, expected = 0, [None]
    notes = [""]
    for rst, visible, control, data in sequence:
        if rst or not visible:
            word, balance, note = CONTROL[control], 0, f"visible was 0 and control was {control:02b}"
        else:
            before = balance
            word, balance = encode(data, balance)
            note = f"data was {data:02x}, and before it, {abs(before)} more {'ones' if before >= 0 else 'zeros'} than {'zeros' if before >= 0 else 'ones'} had been sent" if before else f"data was {data:02x}, and the balance was even"
        expected.append(None if rst else word)
        notes.append(note)
    for i, (rst, visible, control, data) in enumerate(sequence):
        word = s.step(rst=rst, visible=visible, control=control, data=data)["word"]
        if expected[i] is not None and word != expected[i]:
            for later in sequence[i + 1:i + 4]:
                s.step(**dict(zip(("rst", "visible", "control", "data"), later)))
            s.fail(f"In cycle {i}, word should be {expected[i]:010b}, not {'unknown (x)' if word is None else f'{word:010b}'}\n"
                   f"In the cycle before, {notes[i]}", cycle=i, expected={"word": expected[:]}, window=20)
    cx.log.success(f"✓ {what}")


def test_dc7(cx):
    rnd = cx.rng.randrange
    reset = [(1, 0, 0, 0)] * 2
    pixels = lambda data: [(0, 1, 0, d) for d in data]
    check_encoder(cx, reset + pixels([0x00] * 12 + [0xFF] * 12 + [0x10] * 12), "Repeated bytes stay balanced")
    check_encoder(cx, reset + pixels([rnd(256) for _ in range(600)]), "600 random bytes")
    check_encoder(cx, reset + pixels(rnd(256) for _ in range(37)) + reset + pixels(rnd(256) for _ in range(60)), "A reset clears the balance")


def test_ct8(cx):
    rnd = cx.rng.randrange
    reset = [(1, 0, 0, 0)] * 2
    check_encoder(cx, reset + [(0, 0, c, rnd(256)) for c in (0, 1, 2, 3, 3, 1, 0, 2)], "The four control codes")
    sequence = []
    for _ in range(25):
        sequence += [(0, 1, rnd(4), rnd(256)) for _ in range(rnd(3, 30))] + [(0, 0, rnd(4), rnd(256)) for _ in range(rnd(1, 6))]
    check_encoder(cx, reset + sequence, "25 lines with pixels and gaps: every line starts with an even balance")


def test_sr9(cx):
    s = cx.sim("serializer")
    words = [0b0000011111, 0b1000000001, 0b0101010101] + [cx.rng.getrandbits(10) for _ in range(40)]
    s.reset(3)
    expected, start = [None] * s.cycle, s.cycle
    for w in words:
        expected += [w >> i & 1 for i in range(10)]
    expected.insert(start, None)  # the first bit appears one clock after the word was read
    for i in range(len(words) * 10):
        # In the nine cycles in between, the input can be anything.
        word = words[i // 10] if i % 10 == 0 else cx.rng.getrandbits(10)
        out = s.step(rst=0, word=word)["serial"]
        at = start + i
        if expected[at] is not None and out != expected[at]:
            for _ in range(3):
                s.step(rst=0)
            k = i - 1
            s.fail(f"In cycle {at}, serial should be {expected[at]} (bit {k % 10} of {words[k // 10]:010b}), not {'unknown (x)' if out is None else out}",
                   cycle=at, expected={"serial": expected}, window=28,
                   context=f"The serializer should read the input in cycle {start}, then in every tenth cycle after that. Here it had to read {words[k // 10]:03x} in cycle {start + k // 10 * 10}.")
    cx.log.success(f"✓ {len(words)} words sent, lowest bit first, without a gap")


def test_hd0(cx):
    # A small picture with its own timing: what matters is that the monitor gets what was sent.
    w, h, blank = 64, 48, 24
    ghost = art.SPRITES[cx.rng.randrange(len(art.SPRITES))]
    noise = [cx.rng.getrandbits(24) for _ in range(w * 6)]
    def pixel(x, y):
        if y >= h - 6:
            return noise[(y - h + 6) * w + x]
        if 16 <= x < 48 and 5 <= y < 37:
            c = ghost[(y - 5) // 2] >> 4 * (15 - (x - 16) // 2) & 15
            if c:
                return art.PALETTE[c]
        return (x * 4) << 16 | (y * 5) << 8 | (160 - x)
    stream = []
    for y in range(-4, h + 4):
        for x in range(-blank, w):
            hsync, vsync = int(not -18 <= x < -8), int(not -3 <= y < -1)
            seen = x >= 0 and 0 <= y < h
            # While nothing is visible, the colors don't matter.
            stream.append((pixel(x, y) if seen else cx.rng.getrandbits(24)) << 3 | hsync << 2 | vsync << 1 | int(seen))
    n = len(stream)
    body = [
        "in_rst = 1; {in_r, in_g, in_b, in_hsync, in_vsync, in_visible} = 27'd6;",
        f"for (i = 0; i < {(n + 8) * 10}; i = i + 1) begin",
        "  // Both clocks rise at the same moment, once every ten bits.",
        "  in_clk_bit = 1; if (i % 10 == 0) in_clk_pixel = 1;",
        "  #1; if (i >= 80) sample;",
        "  if (i % 10 == 2) begin if (i >= 40) in_rst = 0;",
        f"    if (i >= 40 && i / 10 - 4 < {n}) {{in_r, in_g, in_b, in_hsync, in_vsync, in_visible}} = memory_stream[i / 10 - 4]; end",
        "  in_clk_bit = 0; if (i % 10 == 5) in_clk_pixel = 0;",
        "  #1;",
        "end"]
    out = cx.batch("hdmi_tx", body, {"stream": (None, stream)})
    wires = [None if None in v else v[1] << 3 | v[0] for v in zip(out["tmds"], out["tmds_clk"])]
    m = Monitor(wires)
    cx.log.success("✓ The monitor locks on to all three channels, and the clock")
    seen = [v & 1 for v in stream]
    if True not in m.visible:
        raise TestFailed("The monitor only receives control codes, but no pixels")
    shift = seen.index(1) - m.visible.index(True)
    if not -8 <= shift <= 40:
        raise TestFailed(f"The first pixel arrives {abs(shift)} words {'too early' if shift > 0 else 'too late'}")
    received = {}
    for i, visible in enumerate(m.visible):
        k = i + shift
        if not 0 <= k < n:
            continue
        x, y = k % (w + blank) - blank, k // (w + blank) - 4
        if visible != bool(seen[k]):
            raise TestFailed(f"Line {y}, column {x}: the monitor received {'a pixel' if visible else 'a control code'}, but `visible` was {seen[k]}")
        if visible:
            received[x, y] = m.pixels[i]
        else:
            hsync, vsync = stream[k] >> 2 & 1, stream[k] >> 1 & 1
            got = m.syncs[i]
            if got != 2 * vsync + hsync:
                raise TestFailed(f"Line {y}, column {x}: hsync was {hsync} and vsync was {vsync}, but the monitor received hsync={got & 1} and vsync={got >> 1}")
    actual = Image(w, h, [received.get((x, y)) for y in range(h) for x in range(w)])
    expected = Image(w, h, [pixel(x, y) for y in range(h) for x in range(w)])
    check_image("What the monitor shows", expected, actual, lambda x, y: f"On the monitor, pixel ({x}, {y})")
    cx.log.success("✓ hsync and vsync arrive on channel 0")
    cx.log.success(f"✓ The monitor shows the right picture ({w}x{h})")
    picture("What the monitor shows", actual, f"{w}x{h} pixels, received from {len(wires):,} bits on each wire")


# ---------------------------------------------------------------- graphics


def test_tx1(cx):
    screen = art.text_screen(cx.rng)
    out = cx.batch("text_layer", SCAN, {
        "char_code": ("out_char_addr", screen),
        "font_row": ("out_font_addr", FONT)})
    shade = {0: 0x101820, 1: 0x46C46C, None: None}
    actual = Image(WIDTH, HEIGHT, [shade[p] for p in out["pixel"]])
    expected = Image(WIDTH, HEIGHT, [shade[FONT[screen[y // 8 * 80 + x // 8] * 8 + y % 8] >> (7 - x % 8) & 1] for y in range(HEIGHT) for x in range(WIDTH)])
    def where(x, y):
        address = y // 8 * 80 + x // 8
        got = out["char_addr"][y * WIDTH + x]
        return f"char_addr was {got}, and should be {address}. Pixel ({x}, {y}), in column {x // 8} and row {y // 8} of the text," if got != address else f"Pixel ({x}, {y}), in the character '{chr(screen[address])}',"
    check_image("Text screen", expected, actual, where)
    cx.log.success("✓ 4,800 characters are in the right place")
    picture("Text screen", actual)


def test_tl2(cx):
    level = art.landscape(cx.rng)
    tiles = art.memory(art.TILES, 256)
    for scroll_x, scroll_y in [(0, 0), (cx.rng.randrange(1, 380), cx.rng.randrange(1, 32)), (cx.rng.randrange(600, 1024), cx.rng.randrange(100, 512))]:
        out = cx.batch("tile_layer", [f"in_scroll_x = {scroll_x}; in_scroll_y = {scroll_y};", *SCAN], {
            "tile": ("out_map_addr", level), "tile_row": ("out_tile_addr", tiles)})
        def pixel(x, y):
            mx, my = (x + scroll_x) % 1024, (y + scroll_y) % 512
            return art.PALETTE[tiles[level[my // 16 * 64 + mx // 16] * 16 + my % 16] >> 4 * (15 - mx % 16) & 15]
        actual = Image(WIDTH, HEIGHT, [None if c is None else art.PALETTE[c] for c in out["color"]])
        expected = Image(WIDTH, HEIGHT, [pixel(x, y) for y in range(HEIGHT) for x in range(WIDTH)])
        title = f"scroll_x = {scroll_x}, scroll_y = {scroll_y}"
        check_image(title, expected, actual, hint=f"The view was scrolled by {scroll_x} pixels horizontally and {scroll_y} vertically.")
        cx.log.success(f"✓ {title}")
        if scroll_x and scroll_x < 600:
            shown = title, actual
    picture(*shown)


def test_sp3(cx):
    rnd = cx.rng.randrange
    images = art.memory(art.SPRITES, 64)
    def scene(what, sprites, everywhere=False):
        """sprites: (x, y, image, flip, enabled)"""
        packed = sum((x | y << 10 | image << 20 | flip << 26 | on << 27) << 32 * i for i, (x, y, image, flip, on) in enumerate(sprites))
        # Like a real beam, including the gaps between the lines. To save time, most scenes only
        # visit the lines around the sprites. Every band starts one line early, to load the sprites.
        lines = set(range(HEIGHT)) if everywhere else {y + d for _, y, _, _, on in sprites if on for d in range(-3, 20)} & set(range(HEIGHT))
        starts = sorted(l for l in lines if l - 1 not in lines)
        bands = [(a, next(l for l in range(a, HEIGHT + 1) if l not in lines)) for a in starts]
        out = cx.batch("sprite_layer", [
            f"in_sprites = 128'h{packed:x};",
            *(f"for (j = {a}; j <= {b}; j = j + 1) for (i = 0; i < 800; i = i + 1) begin "
              f"in_x = i; in_y = j == 0 ? 524 : j - 1; #1; if (j > {a} && i < 640) sample; tick; end" for a, b in bands)],
            {"sprite_row": ("out_sprite_addr", images)})
        def pixel(x, y):
            for sx, sy, image, flip, on in sprites:
                if on and sx <= x < sx + 16 and sy <= y < sy + 16:
                    column = 15 - (x - sx) if flip else x - sx
                    c = images[image * 16 + y - sy] >> 4 * (15 - column) & 15
                    if c:
                        return c
            return 0
        want = [pixel(x, y) for y in range(HEIGHT) for x in range(WIDTH)]
        background = [0x24344D if (x // 16 + y // 16) % 2 else 0x1B2638 for y in range(HEIGHT) for x in range(WIDTH)]
        expected = [art.PALETTE[c] if c else b for c, b in zip(want, background)]
        actual, samples = expected[:], zip(out["opaque"], out["color"])
        for i in (y * WIDTH + x for a, b in bands for y in range(a, b) for x in range(WIDTH)):
            o, c = next(samples)
            actual[i] = None if o is None or (o and c is None) else art.PALETTE[c] if o else background[i]
        # The sprites are small, so cut out the part with all of them, and any pixel that's wrong.
        spots = [(x, y) for x, y, _, _, on in sprites if on and x < WIDTH and y < HEIGHT]
        wrong = [i for i, (e, a) in enumerate(zip(expected, actual)) if e != a]
        if wrong:
            y, x = divmod(wrong[0], WIDTH)
            spots = [min(spots, key=lambda s: abs(s[0] - x) + abs(s[1] - y))] if spots else []
            spots.append((x, y))
        x0, y0 = max(0, min(x for x, _ in spots) - 16), max(0, min(y for _, y in spots) - 16)
        x1, y1 = min(WIDTH, max(x for x, _ in spots) + 32), min(HEIGHT, max(y for _, y in spots) + 32)
        cut = lambda p: Image(x1 - x0, y1 - y0, [p[y * WIDTH + x] for y in range(y0, y1) for x in range(x0, x1)])
        listing = "\n".join(f"Sprite {i}: " + (f"image {im} at ({x}, {y}){', flipped' if flip else ''}" if on else "disabled") for i, (x, y, im, flip, on) in enumerate(sprites))
        check_image(f"{what} (x from {x0} to {x1 - 1}, y from {y0} to {y1 - 1})", cut(expected), cut(actual), lambda x, y: f"Pixel ({x + x0}, {y + y0})", listing)
        cx.log.success(f"✓ {what}")
        return cut(actual)

    x, y = rnd(60, 500), rnd(60, 400)
    scene("One sprite", [(x, y, 0, 0, 1)] + [(rnd(600), rnd(440), 1, 0, 0) for _ in range(3)], everywhere=True)
    x, y = rnd(60, 500), rnd(60, 400)
    shown = scene("Four sprites, two of them flipped", [(x, y, 0, 0, 1), (x + 27, y + 5, 3, 1, 1), (x + 50, y - 7, 1, 0, 1), (x + 75, y + 3, 2, 1, 1)])
    x, y = rnd(60, 500), rnd(60, 400)
    scene("Overlapping sprites", [(x, y, 1, 0, 1), (x + 6, y + 4, 3, 0, 1), (x + 3, y - 5, 2, 0, 1), (x - 5, y + 2, 0, 1, 1)])
    scene("Sprites at the edges of the screen", [(0, 0, 0, 0, 1), (WIDTH - 9, rnd(40, 60), 1, 0, 1), (rnd(20, 40), HEIGHT - 7, 2, 0, 1), (rnd(60, 90), 0, rnd(4, 64), 0, 1)])
    picture("Four sprites", shown)


def test_pg4(cx):
    check_pong(cx)
    check_card(cx)


# How a paddle can meet the ball: its distance from the ball's line just before, and its last move.
PLANS = [(-28, 0), (-60, 0), (4, 0),  # hits in the middle, and with the last 4 lines at both ends
         (-64, 0), (8, 0),            # misses by the smallest possible distance
         (-64, 1), (8, -1),           # hits only because of the last move
         (-60, -1), (4, 1)]           # misses only because of the last move


def check_pong(cx):
    """Plays a long game, with all the close calls."""
    rng, game = cx.rng, Pong(FONT)
    body = ["in_rst = 1; tick; tick; in_rst = 0;"]
    grid = "for (j = 1; j < 480; j = j + 4) for (i = 1; i < 640; i = i + 4) begin in_x = i; in_y = j; #1; sample; tick; end"
    checks = []  # (frame, state, step between pixels, pixels, events)
    def check(frame, step, events):
        body.extend([grid] if step == 4 else SCAN)
        offset = 1 if step == 4 else 0
        pixels = [game.pixel(x, y) for y in range(offset, HEIGHT, step) for x in range(offset, WIDTH, step)]
        checks.append((frame, game.describe(), step, pixels, events))
    check(0, 1, [])
    recent, seen, plans, plan = [], {}, [], None
    frame, look = 0, 0
    # Until every plan was used on both sides, and both scores went from 9 back to 0.
    while plans or plan is None or min(points) < 11:
        if plan is None:
            points = [0, 0]
        frame += 1
        side = int(game.dx > 0)
        distance = ((592 - game.ball[0]) if side else (game.ball[0] - 40)) // 4  # frames until the ball is at the paddle
        if plan is None or (plan[0] != side and distance > 0):
            plans = plans or rng.sample(PLANS * 2, 2 * len(PLANS))
            plan = side, plans.pop()
        buttons = rng.choice([0, 0, 0, 0, 0, LEFT_UP | LEFT_DOWN, RIGHT_UP | RIGHT_DOWN])
        if distance > 0:
            # Where will the ball be, and where does the plan want the paddle to be just before that?
            y, down = game.ball[1], game.dy > 0
            for _ in range(distance):
                y += 4 if down else -4
                down = True if y == 0 else False if y == 472 else down
            offset, last_move = plan[1]
            move = last_move if distance == 1 else (y + offset > game.paddles[side]) - (y + offset < game.paddles[side])
            buttons = buttons & (3 << 2 * (1 - side)) | {-1: 1, 0: 0, 1: 2}[move] << 2 * side
        game.step(buttons)
        body.append(f"in_buttons = {buttons}; in_frame = 1; tick; in_frame = 0; tick;")
        for winner, name in enumerate(("left", "right")):
            if f"{name} player scored" in game.events:
                points[winner] += 1
                if game.scores[winner] == 0:
                    game.events.append(f"the {name} score went from 9 to 0")
        near = [] if distance != 1 else [f"the ball passed the {('left', 'right')[side]} paddle"]
        recent = (recent + [f"frame {frame}: {e}" for e in game.events + (near if not any('hit' in e for e in game.events) else [])])[-4:]
        if distance == 1 and seen.setdefault((plan[1], side), frame) == frame:
            look = frame + 1  # this is when you can see whether it was a hit
        # Look right after the first few events of every kind, and now and then in between.
        new = [e for e in game.events if seen.setdefault(e, 0) < 2]
        for e in game.events:
            seen[e] += 1
        if frame in (1, 2) or new or frame == look or frame % 400 == 0:
            check(frame, 4, list(recent))
    check(frame, 4, list(recent))
    pixels = iter(cx.batch("pong", body, {"font_row": ("out_font_addr", FONT)})["pixel"])
    shade = {0: 0, 1: 0xFFFFFF, None: None}
    for frame, state, step, want, events in checks:
        w, h = WIDTH // step, HEIGHT // step
        actual, expected = Image(w, h, [shade[next(pixels)] for _ in want]), Image(w, h, [shade[p] for p in want])
        hint = f"It should be: {state}" + (". Before that:\n  " + "\n  ".join(events) if events else "")
        offset = 1 if step == 4 else 0
        check_image(f"Pong after {frame} frames", expected, actual, lambda x, y: f"After {frame} frame(s), pixel ({x * step + offset}, {y * step + offset})", hint)
    cx.log.success(f"✓ Pong: {frame:,} frames, with {seen.get('hit the left paddle', 0) + seen.get('hit the right paddle', 0)} hits and "
                   f"{seen.get('left player scored', 0) + seen.get('right player scored', 0)} points")


def check_card(cx):
    """The finished card, with the monitor connected to its wires."""
    buttons = cx.rng.choice([LEFT_UP | RIGHT_DOWN, LEFT_DOWN | RIGHT_UP])
    lint(cx.log, cx.repo, "graphics_card")
    cx.log.plain("Connecting the graphics card to a monitor, for two complete pictures")
    card = Card(cx.log, cx.repo, *MODULES["graphics_card"], FONT)
    cx.sims.append(card)
    wires = card.wires(2 * FRAME + 60, 5, buttons)
    m = Monitor(wires)
    games = [Pong(FONT) for _ in range(2)]
    for steps, game in enumerate(games):
        for _ in range(steps):
            game.step(buttons)
    syncs = [None if s is None else (s & 1, s >> 1) for s in m.syncs]
    image = check_video("Monitor", [int(v) for v in m.visible], syncs, m.pixels, lambda x, y, f: 0xFFFFFF if games[f].pixel(x, y) else 0, "words")
    cx.log.success(f"✓ The monitor received {len(wires) * 4:,} bits, and shows the right pictures")
    picture("On the monitor", image)
    cx.log.success("Your graphics card works!")


STAGES = {
    "sc1": test_sc1, "sy2": test_sy2, "cb3": test_cb3, "bx4": test_bx4, "pt5": test_pt5,
    "tm6": test_tm6, "dc7": test_dc7, "ct8": test_ct8, "sr9": test_sr9, "hd0": test_hd0,
    "tx1": test_tx1, "tl2": test_tl2, "sp3": test_sp3, "pg4": test_pg4,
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
            if "\x1b]7779" in e.details:
                print(e.details, flush=True)  # pictures already contain a version for terminals
            elif e.details:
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
