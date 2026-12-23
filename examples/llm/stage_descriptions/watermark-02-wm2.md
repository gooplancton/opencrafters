In this stage, your model will prefer green tokens.

### A small bonus

The idea is simple: before you choose the next token, add a **bonus** to the logit of every green one. Here, the previous token is ` a`, and the bonus is 2:

| Token | Logit | Color | With the bonus |
|---|---|---|---|
| ` nice` | 7.1 | red | 7.1 |
| ` lovely` | 6.8 | green | **8.8** |
| ` beautiful` | 6.5 | green | 8.5 |
| ` of` | -3.0 | green | -1.0 |

The model would have said ` nice`, but now it says ` lovely`. Both are fine. And ` of` still has no chance, although it's green.

Now think of *"The capital of France is"*. ` Paris` is so far ahead that the bonus doesn't matter, whatever its color is. That's the beauty of this method: it only interferes where the model has a choice.

The size of the bonus is a compromise. A larger one makes the watermark easier to find, but pushes the model towards words it wouldn't have chosen.

### Tests

The tester will give you the key, the bonus, the maximum number of tokens and a prompt:

```bash
$ ./your_program.sh watermark /tmp/opencrafters-llm/wm2/01-model 1234 2.0 20 'The capital of'
 Sz Sint nainelline Sg which
```

It works like `generate`: take the token with the highest logit, but after adding the bonus. The color depends on **one** previous token. For the first new token, that's the last token of the prompt.

### Notes

- All tokens have a color, the special ones too.
- With sampling, it works the same way: add the bonus first, then divide by the temperature and calculate the probabilities.
- Try it with the real model, a few different prompts and a bonus of 2. Can you see a difference? And with a bonus of 10?
