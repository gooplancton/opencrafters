In this stage, you'll make your program much faster, with the most important optimization there is for language models.

### The same work again and again

To generate token 500, your program sends 499 tokens through the model. For token 501, it's 500 tokens, and the first 499 give exactly the same results as before. They can't change, because a token never looks at later ones.

So only the newest token has to go through the model. There's just one place where it needs the others: attention compares its query with the **keys** of all earlier tokens, and averages their **values**.

### The cache

The **KV cache** stores the keys and values of all tokens so far, for every layer:

1. **Prefill:** The whole prompt goes through the model once. Every layer stores its keys and values.
2. **Decode:** For each new token, only that token goes through the model. In every layer, its key and value are added to the cache, and its query is compared with everything in there.

Nothing else is needed from earlier tokens: not their queries, and not the output of the MLP.

The result is exactly the same as before. For a text with n tokens, the model processes about n tokens in total, instead of 1 + 2 + 3 + ... + n. At 640 tokens, that's 320 times less.

### What to watch out for

- **Positions:** The new token isn't at position 0. The rotation needs its real position in the text.
- **The mask:** A single new token may look at everything in the cache. In the prefill, tokens still must not look ahead.
- **Growing:** If you copy the whole cache for every token, you lose time again. You know the maximum length of the text in advance.

### Tests

The tester will first run `generate` as in the earlier stage, and compare the text. Then it uses a larger model:

```bash
$ ./your_program.sh generate /tmp/opencrafters-llm/kv7/03-model 40 Hello
$ ./your_program.sh generate /tmp/opencrafters-llm/kv7/03-model 320 Hello
```

8 times as many tokens should take roughly 8 times as much work. The tester measures the processor time of your program, so other programs on your computer don't matter much. It subtracts the time your program needs to start, and allows a factor of 20. Without a cache, the factor is 30 or more.

### Notes

- The cache is why long conversations need so much memory. In nanochat, each token takes 2 vectors of 1280 numbers in each of 20 layers: 200 KB with 32-bit floats, and 400 MB for the maximum of 2048 tokens. That's why many models have fewer key and value heads than query heads.
- Let your model function take any number of new tokens and a cache. Prefill and decode are then the same code, and the chat in the next stage works too.
