In this stage, you'll find out whether a text contains your watermark.

### Counting green tokens

Whoever writes a text without knowing the key can't know which tokens are green. So about half of them will be, by pure chance. In a text with the watermark, there are clearly more.

To count them, you need the text, the tokenizer and the key. The model isn't necessary. So the check is fast, and it even works if the model is secret.

Turn the text back into tokens first. The first token has no previous one, so you don't know its color. Start with the second.

### How many are suspicious?

12 green tokens out of 20 are nothing special. But 600 out of 1000? It's the same share, but far less likely to be chance. It's like flipping a coin: the more often you flip it, the closer the share of heads gets to one half.

The **z-score** takes that into account. With `green` green tokens out of `n`:

```
z = (green - n/2) / (sqrt(n) / 2)
```

`n/2` is the number you'd expect. `sqrt(n) / 2` is the **standard deviation**: how far the count is typically off by chance. So `z` says how many times larger the surprise is than usual. For the examples above, it's 0.9 and 6.3.

| `z` at least | Happens without a watermark |
|---|---|
| 1 | in 1 of 6 texts |
| 2 | in 1 of 44 texts |
| 3 | in 1 of 740 texts |
| 4 | in 1 of 32,000 texts |
| 5 | in 1 of 3.5 million texts |

Where you draw the line is up to you. If you check a million essays and accuse everyone from 3 on, more than a thousand innocent people are in trouble. That's why 4 or more is a common choice.

### Repetitions

There's a trap: the calculation assumes that every token is a new coin flip. If a text says *"very very very very"*, the pair (` very`, ` very`) appears three times, but its color was only decided once. A song with a chorus could look very suspicious!

So count every pair of a previous token and a token **only once**.

### Tests

The tester will give you a directory with a tokenizer, the key and a text:

```bash
$ ./your_program.sh detect /tmp/opencrafters-llm/wm3/01-tokenizer 1234 ' the time of day ...'
green: 87 of 120
z: 4.93
```

Print the number of green pairs, the number of all pairs, and `z` with two decimals. Some of the texts have the watermark, some don't, some have one with a different key, and some have been edited.

### Notes

- The directory doesn't contain a model.
- What happens to the watermark if someone replaces a word? How many pairs change? And what if they translate the text?
- The tokens you get from a text aren't always the ones the model wrote. For example, it can write ` wa` and `ter`, although the tokenizer has a token for ` water`. That's rare in practice, and costs only a few pairs.
