"""Calls one function of the player's GPU library, in a process of its own (it may crash).

Usage: gpu_run.py <library> <function> <in.npz> <out.npz>
The arguments are the arrays a0, a1... of in.npz. Scalars become int or float.
Every array is passed as float *, and written back to out.npz.
"""

import ctypes
import sys

import numpy as np

library, function, source, target = sys.argv[1:]
data = np.load(source)
arrays = [data[f"a{i}"].copy() for i in range(len(data.files))]
try:
    f = getattr(ctypes.CDLL(library), function)
except AttributeError:
    sys.exit(f'gpu/kernels.cu has no function named "{function}" (is it marked extern "C"?)')
f.restype = None
f(*[a.ctypes.data_as(ctypes.POINTER(ctypes.c_float)) if a.ndim else ctypes.c_int(int(a)) if a.dtype.kind == "i" else ctypes.c_float(float(a))
    for a in arrays])
np.savez(target, **{f"a{i}": a for i, a in enumerate(arrays)})
