In this last stage about watermarks, you'll detect the invisible one.

### What the winners have in common

There are no green tokens to count this time, and no word is more frequent than it should be. But remember how a token wins the race: a large secret number helps a lot. So in a text with the watermark, the secret numbers of the tokens are unusually close to 1.

You don't know the probabilities anymore, but you don't need them. Calculate `u` for every token in the text, as you did when you wrote it, and give it points:

```
points = -ln(1 - u)
```

`ln` is the natural logarithm. The closer `u` is to 1, the more points there are:

| `u` | 0.1 | 0.5 | 0.9 | 0.99 | 0.999 |
|---|---|---|---|---|---|
| Points | 0.11 | 0.69 | 2.30 | 4.61 | 6.91 |

### Is that a lot?

In a text without the watermark, `u` is completely random. A token then gets 1 point on average, and the standard deviation is 1 as well. For `n` tokens together, that makes `n` points, with a standard deviation of `sqrt(n)`. So the z-score is:

```
z = (points - n) / sqrt(n)
```

### Tests

The tester will give you a directory with a tokenizer, the key and a text:

```bash
$ ./your_program.sh detect-invisible /tmp/opencrafters-llm/wm5/01-tokenizer 1234 ' the time of day ...'
tokens: 116
points: 187.31
z: 6.62
```

The secret numbers depend on the 4 previous tokens, so the first token you can check is the fifth. As before, count repetitions only once: if the same 4 tokens and the same next token appear again, skip them.

### Notes

- Where does this watermark hide if the model has no choice, because one token has a probability of nearly 100%? What does that mean for a text full of facts, or for a low temperature?
- Changing one word disturbs more tokens than with the green ones. How many?
- Now try it for real: let nanochat write 150 tokens with `invisible`, and paste its text into `detect-invisible`. Then change a few words, or use a different key.

Congratulations! Your model signs its texts now. Google does something similar with its Gemini models: its method is called SynthID, and it's also a competition between tokens, decided by secret numbers.
