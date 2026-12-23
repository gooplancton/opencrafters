In this extension, you'll make a model write faster, without changing a single word of what it writes.

### Reading is cheaper than writing

To write 5 tokens, a model needs 5 passes, one after the other, because each token depends on the one before. To **read** 5 tokens, it needs a single pass, and that pass gives a prediction after every one of them.

One pass with 5 tokens isn't 5 times as slow as one with a single token. In each pass, all the weights have to travel from memory to the processor, and for a single token that takes most of the time. With several tokens at once, they only travel once.

### Checking guesses

So suppose someone hands you a guess of how the text continues. With one pass, you can check all of it:

| The model reads | Its prediction | The next guess | |
|---|---|---|---|
| `The capital of France` | ` is` | ` is` | ✓ |
| ` is` | ` Paris` | ` Paris` | ✓ |
| ` Paris` | `.` | ` and` | ✗ |
| ` and` | ` the` | | |

Two guesses are right, and can be **accepted**. The third is wrong. But the pass wasn't wasted: at that point the model has already told you the right token, `.`. Everything after the first wrong guess is useless, because it's based on a text that doesn't exist.

If all guesses are right, you even get one more token for free: the prediction after the last guess.

In this stage, someone else does the guessing.

### Tests

The tester will give you two lists of token ids: the text so far, and the guesses.

```bash
$ ./your_program.sh check /tmp/opencrafters-llm/ck1/01-model 512,84,257,300 17,44,102,9,310
accepted: 2
next: 281
```

Print how many guesses you accept, and the token that the model writes after them. A guess is right if it's the token with the highest logit.

### Notes

- So far, you only needed the logits after the last token. Now you need several.
- A guess that's right again after a wrong one doesn't count.
