In this extension, you'll make the model smaller. That matters more than it seems: for each token, a model reads all of its weights from memory, so half the size often means twice the speed.

### Numbers in one byte

A bfloat16 takes 2 bytes, and a 32-bit float 4. Can a weight fit into one? A signed byte can only hold whole numbers from -128 to 127. But the weights in a matrix are all of a similar size, so you can store them as multiples of a small step, the **scale**:

```
scale = largest absolute value / 127
q     = round(weight / scale)          a whole number from -127 to 127
```

To get the weight back, compute `q * scale`. The result is slightly off, by half a step at most. This is called **quantization**.

| Weight | -0.50 | 0.13 | 0.02 | 1.27 |
|---|---|---|---|---|
| Quantized, scale 0.01 | -50 | 13 | 2 | 127 |

### One scale per row

A single very large weight makes the steps larger for all others. So don't use one scale for the whole matrix, but **one for every row**. Then an unusual weight only affects its own row, and the scales take hardly any space.

If a row contains only zeros, use a scale of 1.

### Tests

The tester will give you a model and a directory that doesn't exist yet:

```bash
$ ./your_program.sh quantize /tmp/opencrafters-llm/qz1/01-model /tmp/opencrafters-llm/qz1/02-quantized
```

Create the directory with:

- Copies of `config.json`, `tokenizer.txt` and `special_tokens.json`.
- A new `model.safetensors` with two tensors for each matrix. For `lm_head.weight`, for example:

| Name | Type | Shape |
|---|---|---|
| `lm_head.weight` | `I8` | the same as before |
| `lm_head.scale` | `F32` | `[rows]` |

Replace `.weight` at the end of the name with `.scale`.

### Notes

- This time you have to write the header yourself. Work out all offsets first, then write the size, the header and the data. The order of the tensors is up to you.
- Values exactly between two whole numbers may be rounded in either direction.
