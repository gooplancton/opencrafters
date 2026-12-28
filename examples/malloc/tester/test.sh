#!/bin/sh
# Tester for "Build your own memory allocator" (CodeCrafters tester protocol).
# tester.py runs driver.c, compiled by build.sh, with the player's library.
PYTHONDONTWRITEBYTECODE=1 exec python3 "${TESTER_DIR:-$(dirname "$0")}/tester.py"
