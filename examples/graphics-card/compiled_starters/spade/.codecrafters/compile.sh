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
  if [ "$stem" = "main" ]; then namespace="graphics_card"; else namespace="graphics_card::$stem"; fi
  set -- "$@" "graphics_card,$namespace,$file"
done
spade "$@" -o build/spade.sv
