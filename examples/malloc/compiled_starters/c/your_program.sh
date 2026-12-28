#!/bin/sh
#
# Use this script to run your program LOCALLY.
#
# Note: Changing this script WILL NOT affect how OpenCrafters runs your program.
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit early if any commands fail

# Copied from .codecrafters/compile.sh
#
# - Edit this to change how your program compiles locally
# - Edit .codecrafters/compile.sh to change how your program compiles remotely
(
  cd "$(dirname "$0")" # Ensure compile steps are run within the repository directory
  out="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-malloc-c"
  mkdir -p "$out"
  gcc -std=gnu11 -O2 -g -Wall -Wextra -fPIC -shared -pthread \
    -fno-builtin -ftls-model=initial-exec -fvisibility=hidden \
    -o "$out/liballocator.so.new" src/*.c
  mv "$out/liballocator.so.new" "$out/liballocator.so"
)

# Copied from .codecrafters/run.sh
#
# - Edit this to change how your program runs locally
# - Edit .codecrafters/run.sh to change how your program runs remotely
if [ $# -eq 0 ]; then
  echo "Usage: $0 <command> [arguments...]   runs a command with your allocator" >&2
  exit 1
fi
exec env LD_PRELOAD="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-malloc-c/liballocator.so" "$@"
