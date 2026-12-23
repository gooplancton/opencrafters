In this stage, your model will write its first text.

### One token at a time

A language model writes by predicting the next token, adding it to the text, and starting over:

```
"The capital of France is"             -> " Paris"
"The capital of France is Paris"       -> "."
"The capital of France is Paris."      -> ...
```

Always taking the token with the highest logit is called **greedy decoding**. The same prompt then always gives the same text.

### Start and end

During training, every document started with the special token `<|bos|>` (beginning of sequence). So your prompt has to start with it too, followed by the tokens of the text.

The model ends its text with a special token: stop when it generates `<|assistant_end|>` or `<|bos|>`. They aren't part of the output. Also stop once you've generated the requested number of tokens, or when the text has reached the length in `max_position_embeddings` (2048 tokens in nanochat). The model has never seen longer texts.

### Tests

The tester will give you the maximum number of tokens and a prompt:

```bash
$ ./your_program.sh generate /tmp/opencrafters-llm/gn5/01-model 12 'The capital of'
 con2FFWver^ Theout which a
```

Print only the new text, without the prompt, followed by a newline. The weights are random, so the text is nonsense, but it has to be the right nonsense.

### Notes

- Print each token as soon as you have it, and flush the output. With the real model you can then watch it write.
- Every new token takes longer than the one before, because the whole text goes through the model again. You'll fix that in two stages.
