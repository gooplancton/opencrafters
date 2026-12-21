#!/bin/sh
# Builds the tester (it's written in Rust so it can measure latency precisely).
# OpenCrafters runs this once when building the Docker test image, or before
# each run when testing natively (cargo makes repeated builds instant).
set -e
cd "$(dirname "$0")"
cargo build --release --quiet --locked 2>&1 || cargo build --release --quiet
