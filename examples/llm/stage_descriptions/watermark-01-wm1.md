In this extension, you'll hide a signature in the text your model writes. Nobody notices it when reading, but a small program can find it.

### Watermarks for text

People want to know whether a text comes from a language model. Guessing from the style doesn't work well, and accuses innocent people. A **watermark** is more reliable, because the model puts it there on purpose while it writes.

But where can you hide something in plain text? In the choice of words. At most positions, several tokens would fit equally well: a day can be *nice*, *lovely* or *beautiful*. If a secret rule decides between them, whoever knows the rule can check later how often the text follows it.

### A secret number for every token

The rule needs a random-looking number between 0 and 1 for every token. It must be:

- **repeatable**: the program that checks the text has to get the same numbers as the one that wrote it.
- **different at every position**: if some words were always preferred, readers would notice. So the number also depends on the tokens before it.
- **secret**: only those who know the **key**, a large number, can calculate it.

A random number generator can't do that, but a **hash function** can. It scrambles its input so well that the output looks random, but the same input always gives the same output. This one, from a generator called SplitMix64, works on 64-bit integers without a sign:

```
mix(x):
    x = x + 0x9e3779b97f4a7c15
    x = (x xor (x >> 30)) * 0xbf58476d1ce4e5b9
    x = (x xor (x >> 27)) * 0x94d049bb133111eb
    return x xor (x >> 31)
```

`>>` shifts the bits to the right. Whenever a result of `+` or `*` needs more than 64 bits, only the lowest 64 are kept. For example, `mix(0)` is `0xe220a8397b1dcdaf`.

To combine several numbers, hash them one after the other. For the key, the previous tokens `a` and `b`, and the token `t`:

```
h = mix(key)
h = mix(h + a)
h = mix(h + b)
h = mix(h + t)
```

The secret number is made of the highest 53 bits, because that's how many a 64-bit float can store exactly:

```
u = (h >> 11) / 2^53
```

### Red and green

In the next two stages, tokens will have a color: **green** if `u` is less than 0.5, otherwise **red**. So at every position, about half of all tokens are green, and it's a different half each time.

### Tests

The tester will give you the key, the previous tokens separated by commas, and one or more tokens. Print the secret number and the color of each token:

```bash
$ ./your_program.sh secret 1234 17 412 88 6
0.146564 green
0.058845 green
0.866134 red
```

This command doesn't need a model.

### Notes

- The key can be any integer from 0 to 2^64 - 1.
{{#lang_is_python}}
- Python's integers never overflow. `x & 0xffffffffffffffff` keeps the lowest 64 bits.
- Soon you'll need the secret numbers of all tokens at once. NumPy arrays of the type `np.uint64` do that quickly, and drop the extra bits by themselves. But don't mix them with normal Python integers: depending on the NumPy version, you get floats or an error. Use `np.uint64(30)` instead.
{{/lang_is_python}}
{{#lang_is_rust}}
- In a debug build, Rust stops with an error when a `u64` overflows. `wrapping_add` and `wrapping_mul` say that you want to drop the extra bits.
{{/lang_is_rust}}
- Only the last step is different from token to token, so there's no need to repeat the others.
