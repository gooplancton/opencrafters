#!/bin/sh
# Tester for "Build your own HTTPS server" (CodeCrafters tester protocol).
# Needs Python 3 (standard library only).
PYTHONDONTWRITEBYTECODE=1 exec python3 "${TESTER_DIR:-$(dirname "$0")}/tester.py"
