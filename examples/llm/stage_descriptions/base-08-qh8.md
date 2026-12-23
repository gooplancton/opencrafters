In this stage, you'll start with **attention**, the part of the model that moves information between tokens.

### Queries

In the sentence *"The cat sat down because it was tired"*, the word *it* only makes sense together with *cat*. Attention lets each token look for others that matter to it. For that, each token makes a **query**, which describes what it's looking for. A query is computed by multiplying the token's vector with a matrix of weights:

```
q = W * x          W = model.layers.0.self_attn.q_proj.weight
```

Weight matrices are stored with one row per output. So number `i` of the result is row `i` of `W`, multiplied with `x` number by number, and added up. For example, with 2 outputs and 3 inputs:

```
W = 1  0  2       x = 4       q = 1*4 + 0*5 + 2*6  = 16
    0  3  1           5           0*4 + 3*5 + 1*6  = 21
                      6
```

### Heads

A token can look for several things at once: the subject of the sentence, an opening bracket, the previous word. So the query is cut into `num_attention_heads` equal parts, called **heads**. With a hidden size of 64 and 4 heads, numbers 0 to 15 belong to head 0, numbers 16 to 31 to head 1, and so on. Each head works on its own.

### Tests

The tester will run your program with a list of token ids:

```bash
$ ./your_program.sh query-heads /tmp/opencrafters-llm/qh8/01-model 17 300 5
0.7120 -0.0934 ...
...
```

For each token, print the queries of all heads in layer 0, on one line. These are the steps:

1. Take the embeddings from the last stage.
2. Normalize them again. (The attention layer always normalizes its input. Here it makes almost no difference, but in later layers it does.)
3. Multiply by `q_proj`, and cut the result into heads.
4. Normalize **each head on its own**.

### Notes

- The last step isn't part of the original transformer. It keeps the numbers in a fixed range, which makes training more stable.
- `num_attention_heads` is in `config.json`.
{{#lang_is_python}}
- `x @ W.T` multiplies all tokens at once: each row of `x` is a token.
{{/lang_is_python}}
{{#lang_is_rust}}
- Most of the time of your program will be spent on multiplying matrices. A simple loop is fine for now. Before the real model you'll want to spread the work over all cores, and the `rayon` crate in your `Cargo.toml` helps with that. The compiler can't use SIMD instructions for a plain sum of floats, because that would change the order of the additions. If you compute 16 separate sums and add them at the end, it can.
{{/lang_is_rust}}
