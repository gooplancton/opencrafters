In this stage, you'll start with **attention**, the part of the model that moves information between tokens. The first piece tells the model where each token is.

### Queries

In the sentence *"The cat sat down because it was tired"*, the word *it* only makes sense together with *cat*. Attention lets each token look for others that matter to it. For that, each token makes a **query**, which describes what it's looking for. A query is computed by multiplying the token's vector with a matrix of weights:

```
q = W * x          W = model.layers.0.self_attn.q_proj.weight
```

Weight matrices are stored with one row per output. So number `i` of the result is row `i` of `W`, multiplied with `x` number by number, and added up.

### Heads

A token can look for several things at once: the subject of the sentence, an opening bracket, the previous word. So the query is cut into `num_attention_heads` equal parts, called **heads**. With a hidden size of 64 and 4 heads, numbers 0 to 15 belong to head 0, numbers 16 to 31 to head 1, and so on. Each head works on its own.

### Rotating by the position

So far, a query doesn't depend on where the token is, but *"dog bites man"* and *"man bites dog"* are different. nanochat uses **rotary position embeddings** (RoPE): it rotates each head's numbers by an angle that depends on the position.

A rotation needs two numbers, the coordinates of a point. So the head, with `d` numbers, is cut into two halves `a` and `b`. Number `i` of `a` and number `i` of `b` form a pair:

```
angle = position / rope_theta^(i / (d / 2))        i = 0 ... d/2 - 1

a'[i] = a[i] * cos(angle) + b[i] * sin(angle)
b'[i] = b[i] * cos(angle) - a[i] * sin(angle)
```

Positions count from 0, so the first token isn't rotated at all. Pair 0 turns by one radian per token. Later pairs turn more and more slowly, like the hands of a clock: the fast ones tell neighbors apart, and the slow ones tell the start of a long text from its end.

The useful part comes in the next stage, when two rotated vectors are compared. Turning both by the same angle changes nothing, so the comparison only depends on how far apart the tokens are.

### Tests

The tester will run your program with a list of token ids:

```bash
$ ./your_program.sh queries /tmp/opencrafters-llm/rp8/01-model 17 300 5
0.7120 -0.0934 ...
...
```

For each token, print the queries of all heads in layer 0, on one line. These are the steps:

1. Take the embeddings from the last stage.
2. Normalize them again. (The attention layer always normalizes its input. Here it makes almost no difference, but in later layers it does.)
3. Multiply by `q_proj`, and cut the result into heads.
4. Rotate.
5. Normalize **each head on its own**.

### Notes

- Other models pair the numbers differently, for example 0 with 1 and 2 with 3, or rotate in the other direction. The weights only work with the variant they were trained with.
- The last step isn't part of the original transformer. It keeps the comparisons in the next stage in a fixed range, which makes training more stable.
{{#lang_is_python}}
- `x @ W.T` multiplies all tokens at once: each row of `x` is a token.
{{/lang_is_python}}
{{#lang_is_rust}}
- Most of the time of your program will be spent on multiplying matrices. A simple loop is fine for now. Before the real model you'll want to spread the work over all cores, and the `rayon` crate in your `Cargo.toml` helps with that. The compiler can't use SIMD instructions for a plain sum of floats, because that would change the order of the additions. If you compute 16 separate sums and add them at the end, it can.
{{/lang_is_rust}}
