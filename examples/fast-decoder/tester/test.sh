#!/bin/sh
# Tester for "Build your own FAST decoder" (CodeCrafters tester protocol).
# The tester itself is Python 3 (standard library only): see tester.py.
PYTHONDONTWRITEBYTECODE=1 exec python3 "${TESTER_DIR:-$(dirname "$0")}/tester.py"
