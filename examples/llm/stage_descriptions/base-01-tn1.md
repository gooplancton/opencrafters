Welcome to the LLM challenge! A large language model does one thing: it reads a text and predicts how it continues. Everything else, even answering questions, is built on top of that. The path of a text through the model looks like this:

```
text -> tokens -> embeddings -> 20 layers of attention and MLP -> a probability for every possible next token
```

You'll build each of these steps yourself. At the end of the base stages your program will run **nanochat**, a real chat model with 561 million weights, trained with [Andrej Karpathy's project](https://github.com/karpathy/nanochat) of the same name. Until then, the tester makes small models with the same structure and random weights.

In this stage, you'll look inside a model file.

### What's in a model

A model is mostly a collection of large matrices, called **weights** or **tensors** (a tensor is a list of numbers with a shape, such as 65536 rows by 1280 columns). Training found these numbers. The code that uses them is comparatively short, and it's the same for every model of the same type.

### The safetensors format

The weights are in a file named `model.safetensors`:

```
+----------------------+--------------------+--------------------------+
| size of the header   | header             | the numbers of all       |
| 8 bytes              | JSON, `size` bytes | tensors, one after the   |
| (little-endian)      |                    | other                    |
+----------------------+--------------------+--------------------------+
```

**Little-endian** means that the lowest byte comes first. The header has one entry for every tensor:

```json
{
  "__metadata__": {"format": "pt"},
  "lm_head.weight": {"dtype": "BF16", "shape": [65536, 1280], "data_offsets": [0, 167772160]},
  "model.embed_tokens.weight": {"dtype": "BF16", "shape": [65536, 1280], "data_offsets": [167772160, 335544320]}
}
```

- `dtype` is the type of the numbers.
- `shape` is the number of rows and columns.
- `data_offsets` says where the data starts and ends. You'll need it in the next stage.

`__metadata__` isn't a tensor. Skip it.

### Tests

The tester will run your program with the `tensors` command and the directory of a model:

```bash
$ ./your_program.sh tensors /tmp/opencrafters-llm/tn1/01-model
lm_head.weight BF16 521x64
model.embed_tokens.weight BF16 521x64
model.layers.0.mlp.fc1.weight BF16 256x64
...
```

Print one line for each tensor with its name, type and shape, sorted by name.

### Notes

- The tests need Python 3 with [NumPy](https://numpy.org), whichever language you use: `python3 -m pip install numpy`.
- `./download_model.sh` downloads the real model (1.1 GB). You don't need it until the stage "Meet nanochat", but you can already list its tensors.
