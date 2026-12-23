In this stage, you'll take the first step into the model.

### Vectors instead of numbers

An id like 4181 says nothing about the token. So the model has a table with a row for every token, and each row is a list of numbers: the **embedding** of the token, a **vector** (list of numbers) that describes it. Its length is the **hidden size** of the model: 1280 in nanochat, and less in the small test models.

Nobody chose what the numbers mean. Training put them there. But tokens that are used in similar ways end up with similar rows.

The table is the tensor `model.embed_tokens.weight`. Looking up a token means taking the row with its id.

### Normalization

As data flows through a deep model, the numbers can grow or shrink with every step, until they're useless. To prevent that, nanochat brings vectors to a standard size at several points. It uses **RMS normalization**, which divides a vector by its **root mean square**:

```
rms(x)  = sqrt((x0² + x1² + ... + xn-1²) / n + 0.000001)
norm(x) = x / rms(x)
```

The small number prevents a division by zero. The result points in the same direction as before, but its numbers have a typical size of 1.

nanochat normalizes the embeddings right after the lookup. You'll use the same function in almost every stage from now on.

### Tests

The tester will run your program with a list of token ids:

```bash
$ ./your_program.sh embed /tmp/opencrafters-llm/em7/01-model 17 300 5
0.8213 -1.1420 0.0311 ...
-0.4410 0.9023 1.2071 ...
1.0398 0.2210 -0.6675 ...
```

Print one line for each token with its normalized embedding, with 4 digits after the decimal point. From now on, the tester accepts a difference of 0.002 for lines like these.

### Notes

- `config.json` in the model directory contains the sizes of the model. You'll need these soon: `hidden_size`, `num_hidden_layers`, `num_attention_heads`, `num_key_value_heads` and `rope_theta`.
- Normalize every token on its own, not the whole matrix.
- When something is wrong, the tester tries some typical mistakes, and tells you if one of them leads to your numbers.
