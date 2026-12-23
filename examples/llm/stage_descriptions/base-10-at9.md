In this stage, you'll compute how much every token looks at every other one.

### Keys

A query describes what a token is looking for. Every token also has a **key**, which describes what it has to offer. Keys are made exactly like queries, but with the matrix `self_attn.k_proj.weight`: multiply, cut into heads, rotate, normalize.

How well a query fits a key is measured with the **dot product**: multiply the two vectors number by number, and add everything up. The more they point in the same direction, the larger it is.

```
score = (q0*k0 + q1*k1 + ... ) / sqrt(d)         d = numbers per head
```

Without the division, long vectors would get larger scores than short ones.

### Fewer keys than queries

A model can have fewer key heads than query heads, which saves memory later. `num_key_value_heads` says how many there are. Neighboring query heads then share a key head. With 6 query heads and 3 key heads:

| Query head | 0 | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|
| Key head | 0 | 0 | 1 | 1 | 2 | 2 |

All heads have the same size `d`, so `k_proj` has fewer rows than `q_proj`.

### No looking ahead

The model learns to predict the next token. If a token could look at the ones after it, it could simply copy the answer. So every token may only look at **itself and the tokens before it**. This is called **causal** attention. The scores of all later tokens are replaced with minus infinity.

### Softmax

At the end, the scores of each token become **weights** that are positive and add up to 1. The function for this is **softmax**:

```
weight[i] = exp(score[i]) / (exp(score[0]) + exp(score[1]) + ...)
```

Higher scores get larger weights, and minus infinity becomes 0. A weight of 0.3 means: 30% of what this token takes in comes from that one.

### Tests

The tester will give you the number of a query head, and then the token ids:

```bash
$ ./your_program.sh attention-weights /tmp/opencrafters-llm/at9/01-model 2 17 300 5
1.0000 0.0000 0.0000
0.3817 0.6183 0.0000
0.2951 0.2407 0.4642
```

This is head 2 of layer 0. Print one line for each token, with its weight for every token of the text. The first token can only look at itself.

### Notes

- `exp` of a large number is infinity. If you subtract the largest score from all scores first, the result is the same, and nothing can overflow.
- Compute the softmax for each line on its own.
