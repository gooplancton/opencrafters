Your quantized model still writes sentences. But is it as good as before? In this stage, you'll measure it.

### Loss

A good language model isn't surprised by real text. So give it a text, and look at the probability it gave to each token that actually came next. If the probability was high, all is well. If it was low, the model was surprised. The surprise is measured as the negative logarithm of the probability:

| Probability of the right token | Surprise, `-ln(p)` |
|---|---|
| 100% | 0 |
| 50% | 0.69 |
| 10% | 2.30 |
| 0.1% | 6.91 |

The average over all tokens is the **loss**. It's the number that training tries to make as small as possible, and the usual way to compare language models. A model that has learned nothing, and gives every one of 65,536 tokens the same probability, has a loss of 11.09.

### Reading, not writing

One pass is enough. The prediction after token 0 is compared with token 1, the one after token 1 with token 2, and so on. The last prediction has nothing to be compared with.

### Tests

The tester will give you a text:

```bash
$ ./your_program.sh loss /tmp/opencrafters-llm/ls3/01-model 'The quick brown fox jumps over the lazy dog.'
loss: 10.8475
```

Put `<|bos|>` in front of the text, and print the average loss of all tokens after it, with 4 digits after the decimal point.

### Notes

- The random models have a very high loss. They're not just ignorant, but confidently wrong.
- Now compare the real model with its quantized version, on a few paragraphs of any text. For a short text about the Battle of Hastings, the loss went from 1.7771 to 1.7778. That's a small price for a quarter of the memory.
- People go further than that, down to 4 bits or less. If you want to try, watch the loss.
