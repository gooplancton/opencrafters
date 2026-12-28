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
  out="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-profiler-c"
  mkdir -p "$out"
  gcc -std=gnu11 -D_GNU_SOURCE -O2 -g -Wall -Wextra -o "$out/profiler.new" src/*.c
  mv "$out/profiler.new" "$out/profiler"
)

# Copied from .codecrafters/run.sh
#
# - Edit this to change how your program runs locally
# - Edit .codecrafters/run.sh to change how your program runs remotely
exec "${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-profiler-c/profiler" "$@"
