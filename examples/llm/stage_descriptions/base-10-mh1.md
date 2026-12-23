In this stage, you'll use the attention weights to move information between tokens.

### Values

Queries and keys decide who looks at whom. What's actually passed on is a third vector, the **value**. It's made with `self_attn.v_proj.weight`, and has the same number of heads as the key. Values are **not** rotated and not normalized.

For each query head, the output of a token is the average of the values, using the attention weights:

```
output = weight[0] * value[0] + weight[1] * value[1] + ...
```

If the weights of *it* are 0.8 for *cat* and little for everything else, then this output is mostly the value of *cat*. That's how *it* finds out what it stands for.

### Putting the heads back together

Each head has an output with `d` numbers. Write them one after the other, starting with head 0, and you're back at the hidden size. A last matrix, `self_attn.o_proj.weight`, mixes the results of all heads:

```
x -> q, k, v -> heads -> weights -> average of the values -> join the heads -> o_proj
```

### Tests

The tester will run your program with a list of token ids:

```bash
$ ./your_program.sh attention /tmp/opencrafters-llm/mh1/01-model 17 300 5
0.1120 -0.7734 ...
...
```

The input is the normalized embeddings, normalized again, like in the last two stages. Print the output of the attention in layer 0, one line for each token. The tester uses models with different numbers of heads.

### Notes

- Several query heads share a value head in the same way as a key head.
- Write a function that works for any layer and any input. In two stages, you'll call it for every layer.
{{#lang_is_python}}
- With arrays in the order `(head, token, number)`, a single `@` multiplies the matrices of all heads at once. `reshape` and `transpose` get you there.
{{/lang_is_python}}
