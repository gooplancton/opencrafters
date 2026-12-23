"""Rewrites the one piece of CUDA syntax that isn't valid C++: kernel<<<grid, block>>>(...)."""

import re
import sys

LAUNCH = re.compile(r"\b(\w+(?:<[\w\s,]*>)?)\s*<<<(.*?)>>>\s*(?=\()", re.S)

source = open(sys.argv[1], encoding="utf-8").read()
translated = LAUNCH.sub(r"cuda_cpu::launch(cuda_cpu::config(\2), [](auto... args) { \1(args...); })", source)
print(f'#line 1 "{sys.argv[1]}"')
print(translated, end="")
