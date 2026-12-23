In this stage, you'll build **speculative decoding**. All it takes is someone who guesses well.

### The draft model

A lot of text is easy to predict. After *"The capital of"*, even a tiny model knows that a country is likely to follow. So a second, much smaller model writes a **draft**, which costs little time. The big model, called the **target model**, checks it in one pass:

```
repeat:
    the draft model writes K tokens
    the target model reads them, and accepts those that are right
    add the accepted tokens, and the target model's own next token
```

Each round adds between 1 and K + 1 tokens to the text. The text is always exactly what the target model would have written on its own. A bad draft model only makes it slower, never wrong.

### Rewinding the caches

Both models have a KV cache. After a wrong guess, the caches contain keys and values of tokens that aren't part of the text. They have to be removed. This is easy, because the cache is in the order of the text: only the length has to be corrected.

Think carefully about which tokens each model has seen at the end of a round:

- The target model's own next token hasn't been through either model yet.
- If all guesses were right, the draft model hasn't seen its own last guess either.

### Tests

The tester will give you the target model, the draft model, K, the number of tokens and a prompt:

```bash
$ ./your_program.sh speculate /tmp/.../01-model /tmp/.../02-draft 4 26 'Once upon a time'
 con2FFWver^ Theout which a
passes: 5
```

Print the text as with `generate`, and then the number of passes through the target model, **without** the first one, which reads the prompt. That first pass already gives you the first token.

If `n` tokens are still missing, don't guess more than `n - 1`, because the target model adds one itself. With perfect guesses and K = 4, 26 tokens take 1 token from the first pass and 5 passes with 5 tokens each.

The tester uses draft models that are always right, often right, and never right. The text has to be correct every time, and the number of passes may differ from the expected one by at most 1.

### Notes

- Both models use the same tokenizer.
- Stop at `<|assistant_end|>` or `<|bos|>` as before, even if it's in the middle of a round.
- How large should K be? The more often the guesses are right, the more it pays off to guess further ahead. Values between 3 and 10 are common.
