#!/bin/sh
#
# This script is used to compile your program on OpenCrafters
#
# This runs before .codecrafters/run.sh
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface

set -e # Exit on failure

cargo build --release --target-dir="${OPENCRAFTERS_CACHE_DIR:-/tmp}/opencrafters-build-https-server-rust" --manifest-path Cargo.toml
