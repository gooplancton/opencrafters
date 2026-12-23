#!/bin/sh
# Tester for "Build your own LLM" (CodeCrafters tester protocol).
# Needs Python 3 with NumPy, and a C++ compiler for the GPU stages.
if ! python3 -c "import numpy" 2>/dev/null; then
  echo "The tests need NumPy. Install it for the python3 on your PATH: python3 -m pip install numpy" >&2
  exit 1
fi
PYTHONDONTWRITEBYTECODE=1 exec python3 "${TESTER_DIR:-$(dirname "$0")}/tester.py"
