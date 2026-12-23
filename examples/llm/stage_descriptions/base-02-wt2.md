In this stage, you'll read the numbers themselves.

### Where a tensor is

`data_offsets` contains the start and the end of the data, in bytes. They're counted from the **end of the header**, not from the start of the file:

```
| 8 bytes | header | <- offset 0 is here
```

A tensor with shape `[rows, columns]` is stored row by row. The number at row `r` and column `c` is at index `r * columns + c`.

The tensors aren't always in the same order in the data as in the header, so always use the offsets.

### Number formats

The models in this challenge use two formats:

- **`F32`**: a regular 32-bit float, 4 bytes, little-endian.
- **`BF16`**: a **bfloat16**, 2 bytes, little-endian. It was made for neural networks, which need a large range of numbers but not many digits.

A 32-bit float consists of a sign, an exponent (the size of the number) and a fraction (its digits). A bfloat16 has the same sign and exponent, but only the first 7 bits of the fraction:

```
F32   s eeeeeeee fffffffffffffffffffffff
BF16  s eeeeeeee fffffff
```

For example, the bfloat16 closest to 0.1 is 0.10009765625. The opposite direction is exact: every bfloat16 is a valid 32-bit float once the missing bits are filled with zeros.

### Tests

The tester will ask for one row of a tensor:

```bash
$ ./your_program.sh row /tmp/opencrafters-llm/wt2/01-model model.layers.0.mlp.fc1.weight 17
-0.107422 0.031738 0.227539 ...
```

Print the numbers on one line, separated by spaces, with 6 digits after the decimal point. The tester accepts a difference of 0.0001.

### Notes

- Convert everything to 32-bit floats when you load it. Ordinary processors compute with those much faster than with bfloat16.
- The real model has more than a gigabyte of weights. A **memory map** ({{#lang_is_python}}`numpy.memmap`{{/lang_is_python}}{{#lang_is_rust}}the `memmap2` crate, which is already in your `Cargo.toml`{{/lang_is_rust}}) lets you treat the file like an array in memory. The system then only reads the parts you use.
{{#lang_is_python}}
- NumPy has no type for bfloat16. Read the data as 16-bit integers, and move the bits to the right place.
{{/lang_is_python}}
