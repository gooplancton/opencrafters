#!/bin/sh
# Tester for "Build your own tick-to-trade engine" (CodeCrafters tester protocol).
exec "${TESTER_DIR:-$(dirname "$0")}/target/release/tick-to-trade-tester"
