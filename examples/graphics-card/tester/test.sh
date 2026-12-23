#!/bin/sh
# Tester for "Build your own graphics card" (CodeCrafters tester protocol).
# Simulates your design with Icarus Verilog and Verilator, driven by Python 3 (standard library only).
PYTHONDONTWRITEBYTECODE=1 exec python3 "${TESTER_DIR:-$(dirname "$0")}/tester.py"
