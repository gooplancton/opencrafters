"""Runs whole programs on the player's CPU.

Unlike sim.Simulation, which drives a module cycle by cycle from Python, the
testbench here contains the memory: 64 KiB at address 0, with combinational
reads, seen by both the instruction and the data port. It runs the program and
prints every signal once per cycle; Python then compares the retired
instructions and memory writes with the reference model.
"""

import atexit
import os
import re
import shutil
import subprocess

from rv32 import M32, Model, fields
from sim import RESET, YELLOW, Simulation, TestFailed, find_module, find_sources

MEM_WORDS = 16384
RESET_CYCLES = 2


class Program:
    """An assembled program with the reference model's execution of it.

    It ends when the pc reaches `end` (just after the code), or with an ecall."""

    def __init__(self, name, code, data=None, data_at=0x1000, end=None):
        self.name = name
        self.image = list(code)
        if data:
            self.image += [0] * (data_at // 4 - len(code)) + list(data)
        else:
            self.image += [0x13] * 8  # nops: what a pipeline fetches while the last instructions finish
        self.code_words = len(code)
        self.end = len(code) * 4 if end is None else end
        model = Model(self.image, MEM_WORDS)
        self.trace = []
        while model.pc != self.end:
            self.trace.append(model.step())
            if self.trace[-1].word == 0x73:
                break
            assert len(self.trace) < 100000, f"{name} never ends"
        self.regs = model.regs


class Core(Simulation):
    """A compiled testbench around a CPU: `run` can be called many times."""

    cache = {}

    @classmethod
    def get(cls, log, repo, module, inputs, optional_inputs, required, all_outputs):
        core = cls.cache.get(module)
        if core is None or not {n for n, _ in required} <= {n for n, _ in core.outputs}:
            core = cls(log, repo, module, inputs, optional_inputs, required, all_outputs)
            cls.cache[module] = core
            atexit.register(core.close)
        core.log = log
        return core

    def __init__(self, log, repo, module, inputs, optional_inputs, required, all_outputs):
        # Connect the ports of later stages too, if the player has them already.
        found = find_module(find_sources(repo), module)
        outputs = list(required)
        if found:
            ports = found[1]
            inputs = inputs + [i for i in optional_inputs if self._port(ports, i[0], "input")]
            packed, total = ports.get("output__", (None, 0))[1], 0
            if any(self._port(ports, n, "output") for n, _ in all_outputs):
                outputs = [o for o in all_outputs if o in required or self._port(ports, o[0], "output")]
            else:
                prefix = []
                for name, width in all_outputs:
                    prefix.append((name, width))
                    total += width
                    if total == packed:
                        outputs = prefix if len(prefix) >= len(required) else outputs
                        break
        super().__init__(log, repo, module, inputs, outputs, all_outputs)

    def _declare_input(self, name, width):
        if name in ("imem_rdata", "dmem_rdata"):
            address = f"out_{name[:4]}_addr"
            if name == "dmem_rdata" and "dmem_addr" not in [n for n, _ in self.outputs]:
                return f"  wire [31:0] in_{name} = 32'd0;"
            return f"  wire [31:0] in_{name} = {address} < {MEM_WORDS * 4} ? mem[{address}[15:2]] : 32'd0;"
        if name == "rst":
            return "  reg in_rst = 1'b1;"
        return f"  reg [{width - 1}:0] in_{name};\n  initial if (!$value$plusargs(\"{name}=%d\", in_{name})) in_{name} = 0;"

    def _write_testbench(self, instance, conns, decls):
        names = [n for n, _ in self.outputs]
        if self.unpack:
            low = sum(w for _, w in self.unpack)
            for name, width in self.unpack:
                low -= width
                if name in names:
                    decls.append(f"  wire [{width - 1}:0] out_{name} = out_packed[{low + width - 1}:{low}];")
        columns = [f"in_{n}" for n, _ in self.inputs] + [f"out_{n}" for n in names]
        self.columns = [n for n, _ in self.inputs] + names
        writes = "dmem_wmask" in names
        lines = [
            "`timescale 1ns/1ns",
            "module opencrafters_tb;",
            "  reg clk = 1'b0;",
            f"  reg [31:0] mem [0:{MEM_WORDS - 1}];",
            *sorted(decls, key=lambda d: "in_" in d.split("=")[0] and "wire" in d),
            f"  {instance} dut ({', '.join(conns)});",
            "  reg [1023:0] file;",
            "  integer cycle, max_cycles, retired, stop, extra;",
            "  reg [3:0] mask; reg [31:0] addr, data;",
            "  initial begin",
            "    if (!$value$plusargs(\"program=%s\", file)) $finish(0);",
            "    if (!$value$plusargs(\"cycles=%d\", max_cycles)) $finish(0);",
            "    if (!$value$plusargs(\"stop=%d\", stop)) stop = 0;",
            "    if (!$value$plusargs(\"extra=%d\", extra)) extra = 0;",
            "    $readmemh(file, mem);",
            "    retired = 0; mask = 0; addr = 0; data = 0;",
            f"    for (cycle = 0; cycle < max_cycles + {RESET_CYCLES}; cycle = cycle + 1) begin",
            f"      in_rst = cycle < {RESET_CYCLES};",
            "      #1;",
            f'      $display("@ {" ".join(["%h"] * len(columns))}", {", ".join(columns)});',
            *(["      if (!in_rst && out_retire_valid === 1'b1) retired = retired + 1;"] if "retire_valid" in names else []),
            *(["      mask = in_rst ? 4'd0 : out_dmem_wmask; addr = out_dmem_addr; data = out_dmem_wdata;"] if writes else []),
            "      clk = 1'b1; #1;",
            *[f"      if (mask[{b}] === 1'b1 && addr < {MEM_WORDS * 4}) mem[addr[15:2]][{8 * b + 7}:{8 * b}] = data[{8 * b + 7}:{8 * b}];"
              for b in range(4)],
            "      clk = 1'b0; #1;",
            "      if (stop > 0 && retired >= stop) begin",
            "        if (extra == 0) $finish(0);",
            "        extra = extra - 1;",
            "      end",
            "    end",
            "    $finish(0);",
            "  end",
            "endmodule",
            "",
        ]
        self.tb_path = os.path.join(self.workdir, "opencrafters_tb.sv")
        with open(self.tb_path, "w") as f:
            f.write("\n".join(lines))

    def _compile(self, sources):
        self.binary = os.path.join(self.workdir, "sim.vvp")
        proc = subprocess.run(
            ["iverilog", "-g2012", "-s", "opencrafters_tb", "-o", self.binary, self.tb_path, *sources],
            capture_output=True, text=True,
        )
        if proc.returncode != 0:
            msg = (proc.stdout + proc.stderr).strip().replace(self.workdir + "/", "")
            raise TestFailed("Icarus Verilog couldn't compile your design:\n" + "\n".join(msg.splitlines()[:30]))
        self.proc = None

    def close(self):
        if getattr(self, "proc", None) is None:
            shutil.rmtree(self.workdir, ignore_errors=True)

    def execute(self, image, max_cycles, stop=0, extra=0, **values):
        """Runs the memory image; fills self.trace with one {signal: value} per cycle."""
        path = os.path.join(self.workdir, "program.hex")
        with open(path, "w") as f:
            f.write("\n".join(format(w, "x") for w in list(image) + [0] * (MEM_WORDS - len(image))))
        args = [f"+program={path}", f"+cycles={max_cycles}", f"+stop={stop}", f"+extra={extra}"]
        args += [f"+{k}={v}" for k, v in values.items()]
        try:
            proc = subprocess.run(["vvp", "-n", self.binary, *args], capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            raise TestFailed("The simulation didn't finish within 60 seconds: does your design have a combinational loop "
                             "(a wire that depends on itself)?")
        self.trace, noise = [], 0
        for line in proc.stdout.splitlines():
            if line.startswith("@ "):
                raw = line[2:].split()
                self.trace.append({n: (None if re.search("[xXzZ]", v) else int(v, 16)) for n, v in zip(self.columns, raw)})
            elif noise < 40:
                noise += 1  # $display output from the design itself
                print(f"{YELLOW}[your_program]{RESET} {line}", flush=True)
        self.cycle = len(self.trace)
        if self.cycle < max_cycles + RESET_CYCLES and not stop:
            raise TestFailed("The simulation stopped unexpectedly (did your design call $finish?)")

    # ------------------------------------------------------------ checking

    def run(self, program, max_cycles, extra=0, hint=None):
        """Runs a program and compares every retired instruction and memory write.

        Returns the cycle in which each instruction retired (0: the first cycle after reset)."""
        expected = program.trace
        self.execute(program.image, max_cycles, stop=len(expected), extra=extra)
        names = [n for n, _ in self.outputs]
        # Stages before "Stores" don't look at the write port: their programs never write.
        stores = [(i, r) for i, r in enumerate(expected) if r.store]
        check_stores = "dmem_wmask" in names
        done, stored, retired_at = 0, 0, []

        def fail(message, cycle, index, got=None):
            self.fail(f"{program.name}: {message}", cycle=cycle, window=20, signals=self._signals(),
                      context=self._listing(expected, index, got) + (f"\n{hint(expected, index)}" if hint and hint(expected, index) else ""))

        for cycle in range(RESET_CYCLES, len(self.trace)):
            row = self.trace[cycle]
            halted = done == len(expected)
            if check_stores and row["dmem_wmask"] != 0:
                mask, addr, data = row["dmem_wmask"], row["dmem_addr"], row["dmem_wdata"]
                index, want = stores[stored] if stored < len(stores) else (min(done, len(expected) - 1), None)
                if mask is None:
                    fail(f"`dmem_wmask` is x (unknown) at cycle {cycle}: it must be 0 whenever nothing is stored", cycle, min(done, len(expected) - 1))
                if halted and extra:
                    fail(f"memory is written at cycle {cycle}, after the ecall", cycle, done - 1)
                # A store is on the bus at most a few cycles before it retires.
                if want is None or index > done + 6:
                    where = "x" if addr is None else f"0x{addr:08x}"
                    fail(f"unexpected memory write to {where} (`dmem_wmask` = {mask:04b}) at cycle {cycle}: "
                         f"no store instruction should be executing", cycle, min(done, len(expected) - 1))
                w_addr, w_mask, w_data = want.store
                lanes = sum(0xFF << 8 * b for b in range(4) if w_mask >> b & 1)
                what = f"`{want.text()}` at pc 0x{want.pc:08x}"
                if addr is None or addr >> 2 != w_addr >> 2:
                    fail(f"{what} should write to address 0x{w_addr:08x}, but `dmem_addr` is {hex32(addr)}", cycle, index)
                if mask != w_mask:
                    fail(f"{what} (address 0x{w_addr:08x}) should set `dmem_wmask` to {w_mask:04b}, got {mask:04b}", cycle, index)
                if data is None or data & lanes != w_data:
                    fail(f"{what} should put 0x{w_data:08x} on `dmem_wdata` (only the byte lanes in `dmem_wmask` = {w_mask:04b} count), "
                         f"got {hex32(data)}", cycle, index)
                stored += 1
            valid = row["retire_valid"]
            if valid is None:
                fail(f"`retire_valid` is x (unknown) at cycle {cycle}: is every register that drives it reset?", cycle, min(done, len(expected) - 1))
            if not valid:
                continue
            if halted:
                if extra:
                    fail(f"an instruction retires at cycle {cycle}, after the ecall", cycle, done - 1)
                continue
            want, pc, rd, value = expected[done], row["retire_pc"], row["retire_rd"], row["retire_wdata"]
            nth = f"instruction #{done + 1}"
            if pc != want.pc:
                before = ""
                if done:
                    p = expected[done - 1]
                    taken = " (taken)" if p.op == 0x63 and p.redirects else " (not taken)" if p.op == 0x63 else ""
                    before = f", after `{p.text()}` at pc 0x{p.pc:08x}{taken}"
                fail(f"{nth} should be at pc 0x{want.pc:08x}{before}, but `retire_pc` is {hex32(pc)}", cycle, done, "pc")
            what = f"{nth}, `{want.text()}` at pc 0x{want.pc:08x},"
            if rd != want.rd:
                target = f"write x{want.rd}" if want.rd else "not write a register (`retire_rd` = 0)"
                fail(f"{what} should {target}, but `retire_rd` is {'x (unknown)' if rd is None else rd}", cycle, done, "rd")
            if want.rd and value != want.value:
                fail(f"{what} should write 0x{want.value:08x} to x{want.rd}, got {hex32(value)}", cycle, done, value)
            if check_stores and want.store and (stored == 0 or stores[stored - 1][0] < done):
                fail(f"{what} retired without writing to memory: `dmem_wmask` was never set", cycle, done)
            retired_at.append(cycle - RESET_CYCLES)
            done += 1
        if done < len(expected):
            want = expected[done]
            last = retired_at[-1] + RESET_CYCLES if retired_at else None
            limit = len(self.trace) - RESET_CYCLES
            if last is not None and limit - retired_at[-1] < 30:
                fail(f"only {done} of {len(expected)} instructions retired in {limit} cycles: your CPU is too slow for this program", last, done)
            fail(f"nothing retires after {done} of {len(expected)} instructions: expected `{want.text()}` at pc 0x{want.pc:08x} next "
                 f"(waited until cycle {len(self.trace) - 1})", min(last + 6, self.cycle - 1) if last is not None else min(12, self.cycle - 1), done)
        return retired_at

    def _signals(self):
        order = ["imem_addr", "imem_rdata", "dmem_addr", "dmem_rdata", "dmem_wdata", "dmem_wmask",
                 "retire_valid", "retire_pc", "retire_rd", "retire_wdata", "halted"]
        return [n for n in order if n in self.columns]

    def _listing(self, expected, index, got=None):
        """The last few instructions, with the values they should have produced."""
        lines = ["", "The program up to here, with the correct results:"]
        for i in range(max(0, index - 5), index + 1):
            r = expected[i]
            result = f"x{r.rd} = 0x{r.value:08x}" if r.rd else ""
            if r.store:
                result = f"mem[0x{r.store[0]:08x}] = x{fields(r.word)['rs2']} = 0x{r.b:08x}"
            elif r.op == 0x63:
                result = "taken" if r.redirects else "not taken"
            lines.append(f"{'  > ' if i == index else '    '}0x{r.pc:08x}  {r.text():<26} {result}".rstrip())
        r = expected[index]
        f = fields(r.word)
        reads = [f"x{n} = 0x{v:08x}" for n, v in dict([(f["rs1"], r.a), (f["rs2"], r.b)]).items() if n in r.sources()]
        if reads:
            lines.append(f"    where {', '.join(reads)}")
        return "\n".join(lines)


def hex32(value):
    return "x (unknown)" if value is None else f"0x{value & M32:08x}"
