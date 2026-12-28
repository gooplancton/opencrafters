#!/bin/sh
#
# This script is used to run your program on OpenCrafters
#
# This runs after .codecrafters/compile.sh
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit on failure

if [ $# -eq 0 ]; then
  echo "Usage: $0 <command> [arguments...]   runs a command with your allocator" >&2
  exit 1
fi

# LD_PRELOAD loads your library before all others, so the command and every
# library it uses find your malloc first.
exec env LD_PRELOAD="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-malloc-rust/release/liballocator.so" "$@"
