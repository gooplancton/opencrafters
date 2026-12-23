In this stage, you'll go the other way: from text to tokens. The method is **byte pair encoding** (BPE), and almost every large language model uses it.

### Merging pairs

There's usually more than one way to write a word with the tokens in the list. The model was trained with one of them, so you have to find exactly that one. The rule is:

1. Start with one token for every byte. All 256 single bytes are in the list.
2. Look at every pair of neighbors. If you glue their bytes together, is the result a token too?
3. Of all the pairs where it is, merge the one whose result has the **lowest id**. If there are several with the same id, take the first.
4. Repeat until no pair can be merged.

For example, `" the"` (with a space in front) starts as four bytes:

| Step | Tokens | Possible merges |
|---|---|---|
| Start | `" "` `t` `h` `e` | `" t"` = 256, `he` = 258, `th` = 364 |
| Merge `" t"` | `" t"` `h` `e` | `he` = 258, `" th"` = 296 |
| Merge `he` | `" t"` `he` | `" the"` = 261 |
| Merge `" the"` | `" the"` | none |

These are the ids in nanochat's tokenizer. A number after `=` is the id of the merged token.

### Why the lowest id?

The ids are in the order in which the tokens were created during training, starting with the most common pair. Repeating the merges in the same order gives the same tokens as in training. You'll train a tokenizer yourself in two stages.

### Tests

The tester will run your program with a single word, often with a space in front:

```bash
$ ./your_program.sh merge /tmp/opencrafters-llm/mg4/01-model ' attention'
2722
```

Print the token ids, separated by spaces. If your answer is wrong, the tester shows the correct merges step by step.

### Notes

- After a merge there are new neighbors, so there can be new pairs too.
- The longest token isn't always the right one. Taking the longest match from the left is a different method, and gives different tokens.
- You'll need to look up the id for a sequence of bytes very often. A hash map makes that fast.
