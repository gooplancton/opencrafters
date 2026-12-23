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
  cargo build --release --target-dir="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-llm-rust" --manifest-path Cargo.toml
  if command -v nvcc >/dev/null 2>&1 || command -v "${CXX:-c++}" >/dev/null 2>&1; then
    sh gpu/build.sh "${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-llm-rust/libkernels.so"
  fi
)

# Copied from .codecrafters/run.sh
#
# - Edit this to change how your program runs locally
# - Edit .codecrafters/run.sh to change how your program runs remotely
export GPU_LIBRARY="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-llm-rust/libkernels.so"
exec "${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-llm-rust/release/opencrafters-llm" "$@"
