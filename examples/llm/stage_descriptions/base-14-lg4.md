In this stage, your model will make its first prediction.

### Logits

The final vector of a token describes what could come after it. A last matrix, `lm_head.weight`, has one row for every token the model knows. Multiplying it with the final vector gives one score per token, called a **logit**. The higher the logit, the better the token fits as the next one.

nanochat then limits the logits to the range from -15 to 15, so that the model can't become overly sure of itself:

```
logit = 15 * tanh(logit / 15)
```

**tanh** is a function that stays between -1 and 1. Small numbers hardly change, and large ones are squeezed towards the limit.

### Probabilities

Softmax turns the logits into probabilities. This is what nanochat predicts after `The capital of France is`:

| Token | Logit | Probability |
|---|---|---|
| ` Paris` | 11.85 | 95.1% |
| ` par` | 7.16 | 0.9% |
| ` the` | 6.98 | 0.7% |

### Which token to use

The model makes a prediction after **every** token, because in training it learns from all of them at once. If you want to know what comes after the whole text, you only need the last one. `lm_head` is one of the largest matrices, so don't multiply the other tokens with it.

### Tests

The tester will run your program with a list of token ids:

```bash
$ ./your_program.sh next /tmp/opencrafters-llm/lg4/01-model 17 300 5
412 13.0194 0.4120
88 12.7741 0.3224
301 11.0432 0.0571
7 10.9817 0.0537
229 10.1034 0.0223
```

Print the five most likely tokens, the best one first: id, logit and probability, with 4 digits after the decimal point. The tester accepts a difference of 0.01 for the logits, and 0.002 for the probabilities.
