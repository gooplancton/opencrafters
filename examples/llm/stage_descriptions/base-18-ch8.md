In this stage, you'll turn your program into a chatbot.

### A conversation is a text

A language model only continues text. To make it answer, you give it a text in which an answer comes next. After its main training, nanochat was trained further on conversations in this form:

```
<|bos|>
<|user_start|>Why is the sky blue?<|user_end|>
<|assistant_start|>The sky is blue because...<|assistant_end|>
<|user_start|>Tell me more<|user_end|>
<|assistant_start|>
```

*(The line breaks are only here to make it readable. They aren't in the text.)*

`<|bos|>` appears once, at the very start. After `<|assistant_start|>` it's the model's turn, and it generates tokens until `<|assistant_end|>`.

### Memory

The model itself remembers nothing. It knows what was said earlier only because the whole conversation is in the text. With your KV cache, though, you don't have to start over with each message: the earlier part is still in there. Only what's new goes through the model.

Make sure that the cache and the text always match. When a reply is over, has the model seen all of its tokens? And when a reply is cut off because it's too long, the text still needs an `<|assistant_end|>` before the next message.

### Tests

The tester will write one or more messages to your program's standard input, one per line. The number is the maximum number of tokens for each reply:

```bash
$ printf 'Hello\nTell me more\n' | ./your_program.sh chat /tmp/opencrafters-llm/ch8/02-model 12
```

For each message, print the reply and a newline. Use greedy decoding, so that the replies are always the same. If one is wrong, the tester shows the tokens that the model should have read.

### Notes

- Encode each message on its own. The line break at its end isn't part of it.
- Flush the output after every token, so that people can read along.
