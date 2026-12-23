In this stage, you'll combine speculative decoding with sampling. That sounds impossible at first: how do you check a guess if the right answer is random?

### The goal

With sampling, there isn't one right token. There are probabilities. So the goal is a different one: every text must be **exactly as likely** as if the target model had written it alone. Nobody who looks at the results may be able to tell that a draft model was involved.

### Accepting with a probability

At some position, let `p` be the probabilities of the target model and `q` those of the draft model. The draft model chooses a token at random, with the probabilities `q`. Say it's token `x`:

- If `p[x]` is at least as large as `q[x]`, accept it.
- If it's smaller, the draft model chooses `x` too often. So accept it only with a probability of `p[x] / q[x]`.

Take a model that knows only two tokens:

| | Token A | Token B |
|---|---|---|
| Target model `p` | 60% | 40% |
| Draft model `q` | 90% | 10% |

The draft model says A in 90% of cases. You accept that with a probability of 60/90, so A gets through in 60% of cases, exactly as often as it should. B is always accepted, which gives 10%.

### After a rejection

In the remaining 30% of cases, the guess was rejected, and a different token is needed. It can't simply be chosen with `p`: A already has its 60%, and would get even more. What's missing is 30% for B. In general, the tokens that the draft model chooses too rarely have to make up for it, each in proportion to what it still lacks:

```
max(0, p[x] - q[x])        divided by the sum over all tokens
```

After a rejection, all later guesses are thrown away, as before. If all guesses are accepted, the target model adds one more token, chosen with its own probabilities.

### Tests

The tester will give you both models, K, the number of texts, the number of tokens in each text, and the token ids of the prompt:

```bash
$ ./your_program.sh speculative-sample /tmp/.../01-model /tmp/.../02-draft 3 1500 2 17 300 5
412 88
91 7
...
accepted: 1331 of 3000
```

Write 1500 random continuations of the prompt, with 2 tokens each. All of them use a temperature of 1 and all tokens. Print one per line. At the end, print how many guesses were accepted, and how many were **checked**. Guesses after a rejected one don't count as checked. In this stage, guess up to K tokens, but never more than are still missing. If the accepted guesses already complete the text, the target model doesn't add another token.

The tester compares how often each token and each pair of tokens occurs with the probabilities of the target model. With K = 1, it also checks the share of accepted guesses.

### Notes

- Start each continuation with the caches as they were after the prompt. It would be a waste to read the prompt 1500 times.
- `p` and `q` have to be the probabilities at the same position. An offset of one is the most common mistake here.
- The better the draft model, the more `p` and `q` overlap, and the more guesses are accepted. The share is the sum of `min(p[x], q[x])` over all tokens.
