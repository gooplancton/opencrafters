#!/bin/sh
#
# This script is used to compile your program on OpenCrafters
#
# This runs before .codecrafters/run.sh
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit on failure

out="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-malloc-c"
mkdir -p "$out"

# -fno-builtin: the compiler knows what malloc and calloc do. Without this flag
# it may replace the inside of your calloc with... a call to calloc.
# -ftls-model=initial-exec: makes `__thread` variables fast in a library that is
# loaded at startup.
gcc -std=gnu11 -O2 -g -Wall -Wextra -fPIC -shared -pthread \
  -fno-builtin -ftls-model=initial-exec -fvisibility=hidden \
  -o "$out/liballocator.so.new" src/*.c
mv "$out/liballocator.so.new" "$out/liballocator.so"
