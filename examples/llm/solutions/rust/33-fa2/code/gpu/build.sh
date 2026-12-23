#!/bin/sh
# Builds gpu/kernels.cu into a library that your program can load.
#
# With NVIDIA's compiler (nvcc) on your PATH, the kernels run on your GPU.
# Without it, they run on the CPU (see gpu/cpu/cuda_runtime.h). Set
# OPENCRAFTERS_GPU=cpu to use the CPU even if you have nvcc.
#
# Usage: gpu/build.sh <library to create>
set -e
here="$(cd "$(dirname "$0")" && pwd)"
out="$1"
mkdir -p "$(dirname "$out")"

# Nothing to do if the library was already built from the same code.
key="$(cat "$here/kernels.cu" "$here/build.sh" "$here"/cpu/*.* | cksum) $(command -v nvcc || true) $OPENCRAFTERS_GPU $CXX"
if [ -f "$out" ] && [ "$(cat "$out.key" 2>/dev/null)" = "$key" ]; then
  exit 0
fi
rm -f "$out" "$out.key"

if [ "$OPENCRAFTERS_GPU" != "cpu" ] && command -v nvcc >/dev/null 2>&1; then
  nvcc -std=c++17 -O3 -shared -Xcompiler -fPIC -o "$out" "$here/kernels.cu"
else
  python3 "$here/cpu/translate.py" "$here/kernels.cu" >"$out.cpp"
  # Reordering float additions is allowed, like on a GPU, so loops can use SIMD.
  "${CXX:-c++}" -std=c++17 -O3 -fassociative-math -fno-signed-zeros -fno-trapping-math -fno-math-errno \
    -Wall -Wno-unknown-pragmas -Wno-unused-function -shared -fPIC -pthread -I "$here/cpu" -o "$out" "$out.cpp"
fi
printf '%s\n' "$key" >"$out.key"
