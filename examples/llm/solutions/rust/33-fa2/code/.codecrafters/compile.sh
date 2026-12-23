#!/bin/sh
#
# This script is used to compile your program on OpenCrafters
#
# This runs before .codecrafters/run.sh
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit on failure

cargo build --release --target-dir="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-llm-rust" --manifest-path Cargo.toml

# The GPU extensions need a C++ compiler. Nothing else does.
if command -v nvcc >/dev/null 2>&1 || command -v "${CXX:-c++}" >/dev/null 2>&1; then
  sh gpu/build.sh "${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-llm-rust/libkernels.so"
fi
