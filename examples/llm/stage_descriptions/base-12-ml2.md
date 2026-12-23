In this stage, you'll build the second half of a layer. It's simpler than attention.

### Thinking about each token

Attention collects information from other tokens. The **MLP** (multi-layer perceptron) then processes it, for every token on its own. It consists of two matrices, with a function in between:

```
y = fc1 * x                four times as many numbers as x
y = relu(y)²               for each number on its own
z = fc2 * y                back to the hidden size
```

**ReLU** replaces negative numbers with 0 and keeps the others. nanochat also squares the result.

Without a function like this, the two matrices would be useless: multiplying by two matrices in a row is the same as multiplying by a single one. The bend at zero lets the model make decisions. You can think of each row of `fc1` as a question about the token. If the answer is negative, nothing happens. If it's positive, the matching column of `fc2` is added to the result.

Two thirds of the weights in nanochat's layers are in the MLPs, and much of what the model knows about the world seems to be stored there.

The matrices are `model.layers.0.mlp.fc1.weight` and `model.layers.0.mlp.fc2.weight`.

### Tests

The tester will run your program with a list of token ids:

```bash
$ ./your_program.sh mlp /tmp/opencrafters-llm/ml2/01-model 17 300 5
0.4011 -0.0398 ...
...
```

The input is the same as in the last stage: the normalized embeddings, normalized again. Print the output of the MLP in layer 0, one line for each token.

### Notes

- Square **after** the ReLU. In the other order, the ReLU would have nothing left to do.
