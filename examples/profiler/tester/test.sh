#!/bin/sh
# Tester for "Build your own profiler" (CodeCrafters tester protocol).
# The tester is Python 3 (standard library only), and compiles small programs with GCC.
PYTHONDONTWRITEBYTECODE=1 exec python3 "${TESTER_DIR:-$(dirname "$0")}/tester.py"
