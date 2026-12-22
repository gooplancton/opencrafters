"""Cycle-by-cycle simulation of the player's module with Icarus Verilog.

The tester generates a small testbench around the module under test. Each
cycle, the testbench reads the input values on stdin, lets combinational logic
settle, prints the outputs, then pulses the clock: a lockstep protocol that
lets Python testbenches react to the design like cocotb, with no extra
dependencies.

Works with hand-written SystemVerilog (src/**/*.sv) and with the Verilog the
Spade compiler generates (build/spade.sv): Spade's port naming (name_i inputs,
name_o inverted outputs, a packed output__ return value) is handled here.
"""

import base64
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile

YELLOW, BLUE, GREEN, RED, DIM, RESET = "\033[33m", "\033[94m", "\033[92m", "\033[91m", "\033[2m", "\033[0m"


class TestFailed(Exception):
    def __init__(self, message, details=""):
        super().__init__(message)
        self.details = details  # waveforms, printed without the error color
        self.context = ""  # more information, printed without the error color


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


# ---------------------------------------------------------------- sources


def find_sources(repo):
    """Verilog sources: hand-written ones in src/, generated ones in build/."""
    files = []
    for pattern in ("src/**/*.sv", "src/**/*.v", "build/**/*.sv", "build/**/*.v"):
        files += glob.glob(os.path.join(repo, pattern), recursive=True)
    return sorted(set(files))


MODULE_RE = re.compile(r"\bmodule\s+(\\\S+|[A-Za-z_][\w$]*)\s*(#\s*\(.*?\)\s*)?\((.*?)\)\s*;", re.S)
DECL_RE = re.compile(r"^\s*(input|output|inout)\b\s*(?:wire|reg|logic|var)?\s*(?:signed\s*)?(?:\[\s*(\d+)\s*:\s*(\d+)\s*\])?\s*(.*)$", re.S)


def strip_comments(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def parse_ports(header, body):
    """Returns {name: (direction, width)} for an ANSI or non-ANSI port list."""
    ports = {}
    direction, width = None, 1
    for piece in header.split(","):
        piece = piece.strip()
        if not piece:
            continue
        m = DECL_RE.match(piece)
        if m:
            direction = m.group(1)
            width = int(m.group(2)) - int(m.group(3)) + 1 if m.group(2) else 1
            name = m.group(4).strip()
        else:
            name = piece
        name = name.split("=")[0].strip()
        if direction:
            ports[name] = (direction, width)
        else:
            ports[name] = None  # non-ANSI: declared in the body
    for name, info in list(ports.items()):
        if info is None:
            m = re.search(r"\b(input|output|inout)\b\s*(?:wire|reg|logic)?\s*(?:signed\s*)?(?:\[\s*(\d+)\s*:\s*(\d+)\s*\])?[^;]*\b" + re.escape(name) + r"\b", body)
            if m:
                ports[name] = (m.group(1), int(m.group(2)) - int(m.group(3)) + 1 if m.group(2) else 1)
            else:
                del ports[name]
    return ports


def find_module(sources, name):
    """Finds `name` (or Spade's escaped `\\path::name`) and returns (verilog_name, ports)."""
    found = []
    for path in sources:
        with open(path, encoding="utf-8", errors="replace") as f:
            src = strip_comments(f.read())
        for m in MODULE_RE.finditer(src):
            mod = m.group(1)
            plain = mod.lstrip("\\")
            if plain == name or plain.endswith("::" + name):
                end = src.find("endmodule", m.end())
                found.append((mod, parse_ports(m.group(3), src[m.end():end])))
    if not found:
        return None
    return found[0]


# ---------------------------------------------------------------- simulation


class Signal:
    def __init__(self, name, width):
        self.name, self.width = name, width


class Simulation:
    """A running simulation of one module.

    inputs/outputs: [(name, width)] in the order the stage defines. Outputs
    may be a prefix of `all_outputs` (outputs added by later stages)."""

    def __init__(self, log, repo, module, inputs, outputs, all_outputs=None):
        self.log = log
        self.module = module
        self.inputs = inputs
        self.outputs = outputs
        self.trace = []  # [{signal: value}] per cycle
        self.cycle = 0
        self.workdir = tempfile.mkdtemp(prefix="opencrafters-sim-")
        sources = find_sources(repo)
        if not sources:
            raise TestFailed("No Verilog sources found: expected .sv files in src/ (SystemVerilog) or build/ (Spade)")
        found = find_module(sources, module)
        if not found:
            raise TestFailed(f"Couldn't find a module named `{module}` in {', '.join(os.path.relpath(s, repo) for s in sources)}")
        verilog_name, ports = found
        self._connect(verilog_name, ports, all_outputs or outputs)
        self._compile(sources)

    def _port(self, ports, name, direction):
        for candidate in (name, name + ("_i" if direction == "input" else "_o")):
            if candidate in ports and ports[candidate][0] == direction:
                return candidate
        return None

    def _connect(self, verilog_name, ports, all_outputs):
        conns, decls = [], []
        self.clock = self._port(ports, "clk", "input")
        if self.clock:
            conns.append(f".{self.clock}(clk)")
        for name, width in self.inputs:
            port = self._port(ports, name, "input")
            if not port:
                raise TestFailed(f"Module `{self.module}` has no input named `{name}`. Its ports are: {describe_ports(ports)}")
            if ports[port][1] != width:
                raise TestFailed(f"Input `{name}` of `{self.module}` should be {width} bit(s) wide, not {ports[port][1]}")
            decls.append(self._declare_input(name, width))
            conns.append(f".{port}(in_{name})")

        # Outputs: separate ports, or Spade's packed output__ (first field in the most significant bits).
        self.unpack = None
        separate = {name: self._port(ports, name, "output") for name, _ in self.outputs}
        if all(separate.values()):
            for name, width in self.outputs:
                port = separate[name]
                if ports[port][1] != width:
                    raise TestFailed(f"Output `{name}` of `{self.module}` should be {width} bit(s) wide, not {ports[port][1]}")
                decls.append(f"  wire [{width - 1}:0] out_{name};")
                conns.append(f".{port}(out_{name})")
            self.display = [f"out_{name}" for name, _ in self.outputs]
        elif "output__" in ports:
            packed = ports["output__"][1]
            fields, total = [], 0
            for name, width in all_outputs:
                fields.append((name, width))
                total += width
                if total == packed:
                    break
            if total != packed or len(fields) < len(self.outputs):
                names = ", ".join(f"{n}: {w} bit(s)" for n, w in self.outputs)
                raise TestFailed(f"`{self.module}` returns {packed} bits, but should return ({names}) in this order")
            self.unpack = fields
            decls.append(f"  wire [{packed - 1}:0] out_packed;")
            conns.append(f".output__(out_packed)")
            self.display = ["out_packed"]
        else:
            missing = [n for n, p in separate.items() if not p]
            raise TestFailed(f"Module `{self.module}` has no output named `{missing[0]}`. Its ports are: {describe_ports(ports)}")

        instance = verilog_name + (" " if verilog_name.startswith("\\") else "")
        self._write_testbench(instance, conns, decls)

    def _declare_input(self, name, width):
        return f"  reg [{width - 1}:0] in_{name} = 0;"

    def _write_testbench(self, instance, conns, decls):
        n_in = len(self.inputs)
        tb = "\n".join([
            "`timescale 1ns/1ns",
            "module opencrafters_tb;",
            "  reg clk = 1'b0;",
            *decls,
            "  integer code;",
            f"  {instance} dut ({', '.join(conns)});",
            "  initial begin",
            "    forever begin",
            f'      code = $fscanf(32\'h8000_0000, "{" ".join(["%h"] * n_in)}", {", ".join(f"in_{n}" for n, _ in self.inputs)});',
            f"      if (code != {n_in}) $finish;",
            "      #1;",
            # Packed outputs are printed in binary, so an unknown bit only affects its own field.
            f'      $display("{" ".join(["%b" if self.unpack else "%h"] * len(self.display))}", {", ".join(self.display)});',
            "      $fflush(32'h8000_0001);",
            "      clk = 1'b1; #1; clk = 1'b0; #1;",
            "    end",
            "  end",
            "endmodule",
            "",
        ])
        self.tb_path = os.path.join(self.workdir, "opencrafters_tb.sv")
        with open(self.tb_path, "w") as f:
            f.write(tb)

    def _compile(self, sources):
        out = os.path.join(self.workdir, "sim.vvp")
        proc = subprocess.run(
            ["iverilog", "-g2012", "-s", "opencrafters_tb", "-o", out, self.tb_path, *sources],
            capture_output=True, text=True,
        )
        if proc.returncode != 0:
            msg = (proc.stdout + proc.stderr).strip().replace(self.workdir + "/", "")
            raise TestFailed("Icarus Verilog couldn't compile your design:\n" + "\n".join(msg.splitlines()[:30]))
        self.proc = subprocess.Popen(["vvp", "-n", out], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)

    def step(self, **values):
        """Applies inputs for one cycle; returns the outputs before the clock edge."""
        row = []
        for name, width in self.inputs:
            v = values.get(name, 0)
            row.append(format(v & ((1 << width) - 1), "x"))
        try:
            self.proc.stdin.write(" ".join(row) + "\n")
            self.proc.stdin.flush()
        except BrokenPipeError:
            raise TestFailed("The simulation stopped unexpectedly")
        line = self.proc.stdout.readline()
        while line and not re.fullmatch(r"[0-9a-fA-FxXzZ ]+\n?", line):
            # $display output from the design itself.
            print(f"{YELLOW}[your_program]{RESET} {line.rstrip()}", flush=True)
            line = self.proc.stdout.readline()
        if not line:
            raise TestFailed("The simulation stopped unexpectedly (did your design call $finish?)")
        raw = line.split()
        if self.unpack:
            bits = raw[0]  # binary, most significant bit first
            outs, pos = {}, 0
            for name, width in self.unpack:
                field = bits[pos:pos + width]
                outs[name] = None if re.search(r"[xXzZ]", field) else int(field, 2)
                pos += width
        else:
            outs = {name: (None if re.search(r"[xXzZ]", v) else int(v, 16)) for (name, _), v in zip(self.outputs, raw)}
        record = dict(values)
        for name, _ in self.inputs:
            record.setdefault(name, 0)
        record.update({n: outs.get(n) for n, _ in self.outputs})
        self.trace.append(record)
        self.cycle += 1
        return {n: outs.get(n) for n, _ in self.outputs}

    def reset(self, cycles=2, **values):
        for _ in range(cycles):
            self.step(rst=1, **values)

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()
        shutil.rmtree(self.workdir, ignore_errors=True)

    # ------------------------------------------------------------ reporting

    def fail(self, message, cycle=None, expected=None, signals=None, window=40, context=""):
        """Raises TestFailed with a waveform of the cycles leading to `cycle`.

        expected: {signal: [values per traced cycle]} drawn as mismatches."""
        cycle = self.cycle - 1 if cycle is None else cycle
        names = signals or [n for n, _ in self.inputs if n != "rst"] + [n for n, _ in self.outputs]
        if any(n == "rst" for n, _ in self.inputs) and "rst" not in names:
            names = ["rst"] + names
        widths = dict(self.inputs + self.outputs)
        start = max(0, cycle - window + 6)
        end = min(len(self.trace), cycle + 6)
        rows = self.trace[start:end]
        wave = {
            "title": f"{self.module}: cycles {start} to {end - 1}",
            "start": start,
            "marker": cycle,
            "signals": [
                {
                    "name": n,
                    "width": widths[n],
                    "values": [r.get(n) for r in rows],
                    **({"expected": [expected[n][i] if i < len(expected[n]) else None for i in range(start, end)]} if expected and n in expected else {}),
                }
                for n in names
            ],
        }
        failure = TestFailed(message, ascii_wave(wave) + osc_wave(wave))
        failure.context = context
        raise failure


def describe_ports(ports):
    return ", ".join(f"{d} {n}" + (f"[{w - 1}:0]" if w > 1 else "") for n, (d, w) in ports.items()) or "(none)"


def ascii_wave(wave, width=72):
    """A compact text rendering for terminals (and git push output).

    One character per cycle, with bus values labelled where they change. When
    a bus changes too often for its labels to fit, every cycle gets a cell
    wide enough to show the value."""
    signals = wave["signals"]
    n = len(signals[0]["values"]) if signals else 0
    marker = wave["marker"] - wave["start"]
    buses = [s for s in signals if s["width"] > 1]
    digits = max([len(format(v, "x")) for s in buses for v in s["values"] if v is not None] + [1])

    def short_runs(first, last):
        for s in buses:
            vals = s["values"][first:last]
            run = 1
            for a, b in zip(vals, vals[1:]):
                if a == b:
                    run += 1
                else:
                    if run < digits + 1:
                        return True
                    run = 1
        return False

    last = min(n, marker + 5)
    cell = 1
    if buses and short_runs(max(0, last - width), last):
        cell = digits + 1
    columns = width // cell
    first = max(0, last - columns)
    idx = list(range(first, last))
    name_w = max([len(s["name"]) for s in signals] + [len("(expected)")]) + 1

    axis = [" "] * (len(idx) * cell)
    step = 10 if cell == 1 else 5
    for k, i in enumerate(idx):
        cycle = wave["start"] + i
        label = str(cycle)
        pos = k * cell + (cell - len(label) if cell > 1 else 0)
        if cycle % step == 0 and 0 <= pos and pos + len(label) <= len(axis):
            axis[pos:pos + len(label)] = list(label)
    lines = ["", f"{DIM}{'cycle'.ljust(name_w)} {''.join(axis)}{RESET}"]

    def cells(sig, values, blank_none):
        out = []
        for k, i in enumerate(idx):
            v = values[i]
            if v is None:
                text = (" " if blank_none else "x") * cell
            elif sig["width"] == 1:
                text = ("‾" if v else "_") * cell
            elif cell > 1:
                text = format(v, "x").rjust(cell)
            elif k == 0 or values[i - 1] != v:
                run = 1
                while k + run < len(idx) and values[idx[k + run]] == v:
                    run += 1
                text = ("|" + format(v, "x"))[:run]
            else:
                text = ""
            out.append(text)
        # Bus labels may span several cycles: pad each cycle's slot.
        row, used = [], 0
        for k, text in enumerate(out):
            if used > k * cell:
                continue
            row.append(text if text else " ")
            used = k * cell + max(len(text), 1)
        return row

    for sig in signals:
        exp = sig.get("expected")
        row = cells(sig, sig["values"], False)
        if exp is not None:
            # Highlight mismatching cycles in red.
            flat = "".join(row)
            row = []
            for k, i in enumerate(idx):
                chunk = flat[k * cell:(k + 1) * cell]
                bad = exp[i] is not None and exp[i] != sig["values"][i]
                row.append(f"{RED}{chunk}{RESET}" if bad else chunk)
        lines.append(f"{sig['name'].ljust(name_w)} {''.join(row)}")
        if exp is not None:
            lines.append(f"{DIM}{'(expected)'.ljust(name_w)} {''.join(cells(sig, exp, True))}{RESET}")
    pointer = [" "] * (len(idx) * cell)
    if first <= marker < last:
        k = marker - first
        pointer[k * cell + cell - 1] = "^"
    lines.append(f"{' ' * name_w} {YELLOW}{''.join(pointer)}{RESET}")
    return "\n".join(lines)


def osc_wave(wave):
    """The same waveform for the web UI, as an invisible OSC 7777 escape sequence."""
    payload = base64.b64encode(json.dumps(wave, separators=(",", ":")).encode()).decode()
    return f"\n\x1b]7777;{payload}\x07"
