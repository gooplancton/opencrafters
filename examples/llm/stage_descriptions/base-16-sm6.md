In this stage, your model will become less predictable.

### Why not always the best token?

Greedy decoding tends to sound dull, and often gets stuck repeating itself. And if you want several different stories, one answer isn't enough. The alternative is **sampling**: choose the next token at random, with the probabilities from the model. If ` Paris` has 95%, it's chosen in 95 of 100 cases.

### Temperature

The **temperature** controls how much is left to chance. Every logit is divided by it before the softmax:

| Logits | Temperature | Probabilities |
|---|---|---|
| 2, 1, 0 | 0.5 | 87%, 12%, 2% |
| 2, 1, 0 | 1 | 67%, 24%, 9% |
| 2, 1, 0 | 2 | 51%, 31%, 19% |

A low temperature makes likely tokens even more likely. A high one gives the others more of a chance.

### Top-k

There are tens of thousands of tokens that don't fit at all. Each has a tiny probability, but together they add up, and a single wrong token can derail a text. **Top-k** sampling only keeps the `k` tokens with the highest logits, and gives all others a probability of 0. The probabilities of the remaining ones have to add up to 1 again.

### Choosing with given probabilities

Imagine the probabilities as pieces of a line from 0 to 1. A piece is as long as its probability. A random point on the line then falls into each piece exactly as often as it should.

### Tests

The tester will give you the temperature, `k`, the number of samples, and the token ids of the text:

```bash
$ ./your_program.sh sample /tmp/opencrafters-llm/sm6/01-model 0.6 5 3000 17 300 5
412
88
412
...
```

Choose the token after the text 3000 times, independently, and print one id per line. A `k` of 0 means that all tokens are allowed. The tester counts how often each token occurs, and compares that with the correct probabilities. It allows for the usual random fluctuations.

### Notes

- The text is the same for all samples, so the model only has to run once.
- Use a different random seed every time. The tester checks that two runs give different samples.
{{#lang_is_rust}}
- Rust's standard library has no random numbers, but the `rand` crate is already in your `Cargo.toml`. `rand::random::<f64>()` gives a number from 0 up to 1, and is seeded differently in every run.
{{/lang_is_rust}}
