#!/bin/sh
#
# This script is used to compile your program on OpenCrafters
#
# This runs before .codecrafters/run.sh
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit on failure

# OPENCRAFTERS_CACHE_DIR persists between test runs in Docker, so only your changes get recompiled.
cargo build --release --target-dir="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-tick-to-trade" --manifest-path Cargo.toml
