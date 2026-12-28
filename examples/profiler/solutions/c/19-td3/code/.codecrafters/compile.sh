#!/bin/sh
#
# This script is used to compile your program on OpenCrafters
#
# This runs before .codecrafters/run.sh
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit on failure

out="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-profiler-c"
mkdir -p "$out"
gcc -std=gnu11 -D_GNU_SOURCE -O2 -g -Wall -Wextra -o "$out/profiler.new" src/*.c
mv "$out/profiler.new" "$out/profiler"
