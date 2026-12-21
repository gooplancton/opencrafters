#!/bin/sh
# Tester for "Build your own tick-to-trade engine" (CodeCrafters tester protocol).
# build.sh compiles it into this cache directory.
exec "${XDG_CACHE_HOME:-$HOME/.cache}/opencrafters-testers/tick-to-trade/release/tick-to-trade-tester"
