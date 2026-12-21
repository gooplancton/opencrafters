#!/bin/sh
# Builds the tester (it's written in Rust so it can measure latency precisely).
# OpenCrafters runs this once when building the Docker test image, or before
# each run when testing natively (cargo makes repeated builds instant).
#
# Build output goes to a cache outside the course directory, so courses stay
# small (OpenCrafters embeds its example courses in its binary).
set -e
cd "$(dirname "$0")"
export CARGO_TARGET_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/opencrafters-testers/tick-to-trade"
cargo build --release --quiet --locked 2>&1 || cargo build --release --quiet
