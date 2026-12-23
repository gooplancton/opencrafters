"""Simulations that run a whole picture at once, instead of cycle by cycle like sim.py.

The testbench contains everything the design talks to (memories, buttons, the
position of the beam) and writes the outputs to a file.
"""

import os
import shutil
import subprocess

from sim import Simulation, TestFailed

TIMEOUT = 120


class Batch(Simulation):
    """Runs `body`, a list of Verilog statements, around a module and returns the samples it takes.

    In `body`, inputs are called in_<name> and outputs out_<name>. The task
    `sample` writes the current outputs, and `tick` pulses clk.
    memories: {input name: (address expression, [values])}, read without delay.
    With None as the address, the body reads the memory itself, as memory_<name>[...]."""

    def __init__(self, log, repo, module, inputs, outputs, body, memories=None, all_outputs=None):
        self.body, self.memories = body, memories or {}
        super().__init__(log, repo, module, inputs, outputs, all_outputs)

    def _connect(self, verilog_name, ports, all_outputs):
        self.widths = dict(self.inputs)
        super()._connect(verilog_name, ports, all_outputs)

    def _declare_input(self, name, width):
        if name in self.memories:
            return f"  wire [{width - 1}:0] in_{name};"
        return super()._declare_input(name, width)

    def _write_testbench(self, instance, conns, decls):
        lines = ["`timescale 1ns/1ns", "module opencrafters_tb;", "  reg clk = 1'b0;", *decls]
        if self.unpack:
            low = sum(w for _, w in self.unpack)
            for name, width in self.unpack:
                low -= width
                lines.append(f"  wire [{width - 1}:0] out_{name} = out_packed[{low + width - 1}:{low}];")
        for name, (address, values) in self.memories.items():
            path = os.path.join(self.workdir, f"{name}.hex")
            with open(path, "w") as f:
                f.write("\n".join(f"{v:x}" for v in values))
            width = self.widths.get(name) or max(values).bit_length()
            lines += [f"  reg [{width - 1}:0] memory_{name} [0:{len(values) - 1}];",
                      f'  initial $readmemh("{path}", memory_{name});']
            if address:
                lines.append(f"  assign in_{name} = memory_{name}[{address}];")
        fields = ", ".join(f"out_{n}" for n, _ in self.outputs)
        lines += [
            "  integer file, i, j, k;",
            f"  {instance} dut ({', '.join(conns)});",
            f'  task sample; $fwrite(file, "{" ".join(["%h"] * len(self.outputs))}\\n", {fields}); endtask',
            f"  task tick; begin #1 clk = 1; #1 clk = 0; end endtask",
            "  initial begin",
            f'    file = $fopen("{os.path.join(self.workdir, "samples.txt")}", "w");',
            *("    " + line for line in self.body),
            "    $fclose(file);",
            "    $finish;",
            "  end",
            "endmodule", ""]
        self.tb_path = os.path.join(self.workdir, "opencrafters_tb.sv")
        with open(self.tb_path, "w") as f:
            f.write("\n".join(lines))

    def _compile(self, sources):
        out = os.path.join(self.workdir, "sim.vvp")
        proc = subprocess.run(["iverilog", "-g2012", "-s", "opencrafters_tb", "-o", out, self.tb_path, *sources], capture_output=True, text=True)
        if proc.returncode != 0:
            msg = (proc.stdout + proc.stderr).strip().replace(self.workdir + "/", "")
            raise TestFailed("Icarus Verilog couldn't compile your design:\n" + "\n".join(msg.splitlines()[:30]))
        self.command = ["vvp", "-n", out]

    def run(self):
        """Returns one list per output, with None for unknown values."""
        try:
            proc = subprocess.run(self.command, capture_output=True, text=True, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            raise TestFailed(f"The simulation didn't finish within {TIMEOUT} seconds. Is there a combinational loop?")
        for line in [l for l in proc.stdout.splitlines() if "$finish called" not in l][:40]:
            print(f"\033[33m[your_program]\033[0m {line}", flush=True)
        with open(os.path.join(self.workdir, "samples.txt")) as f:
            tokens = f.read().split()
        cache = {}
        def value(token):
            if token not in cache:
                try:
                    cache[token] = int(token, 16)
                except ValueError:
                    cache[token] = None
            return cache[token]
        values = [value(t) for t in tokens]
        n = len(self.outputs)
        return [values[i::n] for i in range(n)]

    def close(self):
        shutil.rmtree(self.workdir, ignore_errors=True)


# ---------------------------------------------------------------- the complete card, simulated by Verilator

CARD_WRAPPER = """
module opencrafters_card(input clk_pixel, input clk_bit, input rst, input [3:0] buttons, output [3:0] wires);
  wire [10:0] font_addr;
  wire [2:0] tmds;
  wire tmds_clk;
  reg [7:0] font [0:2047];
  initial $readmemh("%(font)s", font);
  wire [7:0] font_row = font[font_addr];
%(instance)s
  assign wires = {tmds_clk, tmds};
endmodule
"""

CARD_MAIN = """
#include "Vopencrafters_card.h"
#include "verilated.h"
#include <cstdio>
#include <cstdlib>
int main(int argc, char** argv) {
  long pixels = atol(argv[2]), skip = atol(argv[3]);
  FILE* out = fopen(argv[1], "wb");
  Vopencrafters_card* card = new Vopencrafters_card;
  card->buttons = atoi(argv[4]);
  card->rst = 1;
  for (long i = 0; i < pixels * 10; i++) {
    card->clk_bit = 1;
    if (i % 10 == 0) card->clk_pixel = 1;
    card->eval();
    if (i >= skip * 10) fputc(card->wires, out);
    card->clk_bit = 0;
    if (i % 10 == 5) card->clk_pixel = 0;
    card->eval();
    if (i == 45) { card->rst = 0; card->eval(); }
  }
  fclose(out);
}
"""


class Card(Batch):
    """`graphics_card` at full speed: every bit on the wires of several complete pictures."""

    def __init__(self, log, repo, inputs, outputs, font):
        self.font = font
        super().__init__(log, repo, "graphics_card", inputs, outputs, [])

    def _write_testbench(self, instance, conns, decls):
        font = os.path.join(self.workdir, "font.hex")
        with open(font, "w") as f:
            f.write("\n".join(f"{v:x}" for v in self.font))
        body = []
        for conn in conns:
            port, signal = conn[1:-1].split("(")
            body.append(f".{port}({signal.removeprefix('in_').removeprefix('out_')})")
        text = f"  {instance} dut ({', '.join(body)});"
        if self.unpack:
            text = f"  wire [{sum(w for _, w in self.unpack) - 1}:0] packed_outputs;\n  assign {{{', '.join(n for n, _ in self.unpack)}}} = packed_outputs;\n" + text.replace("(packed)", "(packed_outputs)")
        with open(os.path.join(self.workdir, "card.sv"), "w") as f:
            f.write(CARD_WRAPPER % {"font": font, "instance": text})
        with open(os.path.join(self.workdir, "main.cpp"), "w") as f:
            f.write(CARD_MAIN)

    def _compile(self, sources):
        try:
            proc = subprocess.run(
                ["verilator", "--cc", "--exe", "--build", "-j", "4", "-Wno-fatal", "-Wno-lint", "-Wno-style", "-Wno-MULTITOP", "-CFLAGS", "-O1",
                 "--top-module", "opencrafters_card", "--Mdir", "obj", "card.sv", *sources, "main.cpp"],
                capture_output=True, text=True, cwd=self.workdir)
        except FileNotFoundError:
            raise TestFailed("This stage simulates complete pictures with Verilator, which isn't installed. The Docker runner includes it.")
        if proc.returncode != 0:
            lines = [l for l in (proc.stdout + proc.stderr).splitlines() if "%Error" in l] or (proc.stdout + proc.stderr).splitlines()[-20:]
            raise TestFailed("Verilator couldn't compile your design:\n" + "\n".join(lines[:20]))

    def wires(self, pixels, skip, buttons):
        path = os.path.join(self.workdir, "wires.bin")
        try:
            subprocess.run([os.path.join(self.workdir, "obj", "Vopencrafters_card"), path, str(pixels), str(skip), str(buttons)], check=True, timeout=TIMEOUT, capture_output=True)
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
            raise TestFailed("The simulation of the complete card stopped unexpectedly")
        with open(path, "rb") as f:
            return f.read()
