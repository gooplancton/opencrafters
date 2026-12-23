In this stage, you'll put the pieces together. The result is a complete **transformer**.

### Layers

A layer consists of attention and MLP. Each of them **adds** its output to the vectors, instead of replacing them:

```
x = x + attention(norm(x))
x = x + mlp(norm(x))
```

These are called **residual connections**. The vectors run through the model like a shared notebook: each part reads it, and adds a note. That also makes training possible, because each layer only has to learn a small improvement, and not how to pass on everything that came before.

The input is normalized before each part, but the sum itself isn't. Note that the MLP already sees what attention has added.

### The whole model

`num_hidden_layers` says how many layers there are. Layer 1 uses the matrices starting with `model.layers.1`, and so on. After the last layer, the vectors are normalized once more:

```
x = norm(embeddings)
for each layer:
    x = x + attention(norm(x))
    x = x + mlp(norm(x))
x = norm(x)
```

This is all there is. Nanochat has 20 of these layers. Much larger models have more layers with larger matrices, but most of them follow the same plan.

### Tests

The tester will run your program with a list of token ids, for models with 1, 2 and 4 layers:

```bash
$ ./your_program.sh hidden /tmp/opencrafters-llm/bk3/01-model 17 300 5
-0.6120 1.0034 ...
...
```

Print the final vectors, one line for each token.

### Notes

- If the model with one layer works and the others don't, check that every layer uses its own matrices.
