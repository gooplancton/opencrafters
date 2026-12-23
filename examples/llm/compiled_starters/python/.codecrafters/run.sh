#!/bin/sh
#
# This script is used to run your program on OpenCrafters
#
# This runs after .codecrafters/compile.sh
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit on failure

export GPU_LIBRARY="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-llm-python/libkernels.so"
exec python3 -u "$(dirname "$0")/app/main.py" "$@"
