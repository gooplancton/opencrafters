In this stage, you'll write with a watermark that doesn't favor any words.

### The problem with a bonus

With the bonus, green tokens are more likely than they should be. The text is slightly different from what the model wanted to say. Can you do without that?

When you sample, there's a random number behind every choice. Nobody cares where it comes from. So don't change the probabilities at all. Instead, **replace the random numbers with your secret ones**. To the reader they look just as random, but you can calculate them again later.

### A race between tokens

You need a way to choose a token with the right probability, in which every token uses its own secret number. This one goes back to the statistician Emil Gumbel. Every token gets a score from its secret number `u` and its probability `p`, and the highest score wins:

```
score = u ^ (1 / p)
```

`u` is less than 1, so a power makes it smaller, and the lower the probability is, the larger the power gets:

| Token | `p` | `u` | Score |
|---|---|---|---|
| ` nice` | 0.6 | 0.45 | 0.45 ^ 1.67 = 0.264 |
| ` lovely` | 0.3 | 0.92 | 0.92 ^ 3.33 = **0.757** |
| ` awful` | 0.1 | 0.70 | 0.70 ^ 10 = 0.028 |

Unlikely tokens need a `u` very close to 1 to win. And the remarkable part is that they win **exactly** as often as they should: over many random numbers, ` nice` wins in 60% of all races, ` lovely` in 30%, and ` awful` in 10%.

If you don't believe it, try it with real random numbers before you use the secret ones. For the case of two tokens with a probability of 0.5 each, you can also see it without any calculation.

### More previous tokens

That only holds if the secret numbers are new every time. With one previous token, they'd be the same after every ` the`, and the text would soon start to repeat itself. So from now on, use the last **4** tokens. If there are fewer, use those you have.

### Tests

The tester will give you the key, the temperature, `k`, the maximum number of tokens and a prompt:

```bash
$ ./your_program.sh invisible /tmp/opencrafters-llm/wm4/01-model 1234 0.8 50 20 'The capital of'
ichogRchRpt de vpt de v e de I
```

Temperature and `k` work as in the "Sampling" stage: calculate the probabilities first, then choose the token with the highest score. The 4 previous tokens can be part of the prompt.

There's no other randomness involved, so the tester knows exactly what your model has to write.

### Notes

- Many probabilities are tiny, and `u ^ (1 / p)` becomes 0 for all of them. You only want to know which score is the highest. Is there another number you could compare, which is in the same order but doesn't get that small?
- The probability of a token outside of the top `k` is 0. It must never win.
- With the same key, the same prompt now always gives the same text. How could a chatbot avoid that, and still find its watermark later?
