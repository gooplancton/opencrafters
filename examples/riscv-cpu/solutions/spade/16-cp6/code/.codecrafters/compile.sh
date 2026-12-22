#!/bin/sh
#
# This script is used to compile your design on OpenCrafters
#
# It calls the Spade compiler directly (like `swim build` does) and writes the
# generated Verilog to build/spade.sv, which the tester simulates.
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit on failure

mkdir -p build
set --
for file in src/*.spade; do
  stem=$(basename "$file" .spade)
  if [ "$stem" = "main" ]; then namespace="riscv_cpu"; else namespace="riscv_cpu::$stem"; fi
  set -- "$@" "riscv_cpu,$namespace,$file"
done
spade "$@" -o build/spade.sv
