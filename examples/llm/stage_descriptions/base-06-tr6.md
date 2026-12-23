In this stage, you'll find out where the list of tokens comes from. You'll train a tokenizer on a text, like nanochat did on two billion characters from the web.

### Learning merges

Training starts with 256 tokens, one for every byte. It then repeats one step until there are enough tokens:

1. Count how often every pair of neighboring tokens occurs in the text.
2. The most common pair becomes a new token, with the next free id. The first one gets 256.
3. Replace the pair with the new token everywhere.

The text is split into chunks first, with the pattern from the last stage. Pairs never cross the border between two chunks.

Take the text `aaab aaab`, with the chunks `aaab` and `" aaab"`. The byte `a` is 97 and `b` is 98:

| Pair | Count |
|---|---|
| `a` `a` | 4 |
| `a` `b` | 2 |
| `" "` `a` | 1 |

So token 256 is `97 97`. After the merge, the chunks are `aa` `a` `b` and `" "` `aa` `a` `b`, and the next step counts pairs like `256 97`.

### Two rules to make the result unique

- If several pairs are equally common, take the one with the smallest first id. If that's the same too, take the one with the smallest second id.
- Replace from left to right. `a a a` becomes `256 a`, not `a 256`. When you **count**, though, `a a a` contains the pair `a a` twice.

### Tests

The tester will write a text to a file, and ask for a number of tokens in total:

```bash
$ ./your_program.sh train-tokenizer /tmp/opencrafters-llm/tr6/01-text.txt 262
256 97 97
257 97 98
258 256 257
259 32 258
```

Print one line for every new token: its id, and the ids of the two tokens it consists of. With a size of 262, that's up to 6 lines. Stop early if there are no pairs left, as in this example with `aaab aaab`.

### Notes

- The same words occur again and again. If you store every different chunk only once, together with its count, there's much less to do.
- Counting everything again for each token is fast enough here. For 65,536 tokens and gigabytes of text, real implementations only update the counts that a merge changes.
{{#lang_is_python}}
- Open the file with `newline=""`, or Python will change the line breaks.
{{/lang_is_python}}
