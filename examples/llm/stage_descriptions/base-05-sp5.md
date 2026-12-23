In this stage, you'll complete the tokenizer, so that it can handle any text.

### Why text is split first

Merging bytes across a whole text would create tokens like `. The` or `e, a`, which mix the end of one thing with the start of another. So the text is first cut into **chunks**: roughly words, numbers, punctuation and whitespace. Then each chunk is merged on its own, and no token ever crosses the border between two chunks.

```
It's 2026, and they've  ->  [It]['s][ ][20][26][,][ and][ they]['ve]
```

### The pattern

nanochat describes the chunks with a regular expression that comes from GPT-4. At every position, the first alternative that matches wins:

| Alternative | Matches |
|---|---|
| `'(?i:[sdmt]\|ll\|ve\|re)` | The ending of a contraction, such as `'s` or `'LL` |
| `[^\r\n\p{L}\p{N}]?+\p{L}+` | Letters, with at most one other character in front (usually a space) |
| `\p{N}{1,2}` | One or two digits |
| ` ?[^\s\p{L}\p{N}]++[\r\n]*` | Punctuation and symbols, with an optional space in front and any line breaks after it |
| `\s*[\r\n]` | Whitespace up to and including the last line break in it |
| `\s+(?!\S)` | Whitespace, but if there's text after it, without the last character |
| `\s+` | Any other whitespace |

`\p{L}` is any letter in any language, and `\p{N}` any kind of digit or number. `(?i:...)` ignores upper and lower case. `?+` and `++` work like `?` and `+`, but never give back what they've matched.

As one line:

```
'(?i:[sdmt]|ll|ve|re)|[^\r\n\p{L}\p{N}]?+\p{L}+|\p{N}{1,2}| ?[^\s\p{L}\p{N}]++[\r\n]*|\s*[\r\n]|\s+(?!\S)|\s+
```

`\s+(?!\S)` is the least obvious one. In `two   words`, it takes two of the three spaces and leaves the last one, so that the next chunk is `" words"` as usual.

### Tests

The tester will run your program with all kinds of text, including line breaks, other languages and emoji:

```bash
$ ./your_program.sh encode /tmp/opencrafters-llm/sp5/01-model 'Hello, world!'
72 474 111 44 881 33
```

Print the token ids, separated by spaces.

### Notes

{{#lang_is_python}}
- Python's built-in `re` module doesn't know `\p{L}`. You can install the [`regex`](https://pypi.org/project/regex/) package, which understands the pattern as it is, or write the splitting by hand with the `unicodedata` module: the category of every letter starts with `L`, and that of every number with `N`.
{{/lang_is_python}}
{{#lang_is_rust}}
- The `regex` crate doesn't support `(?!...)`. The `fancy-regex` crate does, and it's already in your `Cargo.toml`.
{{/lang_is_rust}}
- Special tokens don't come from text. If someone types `<|bos|>`, encode it like any other characters. Otherwise users could fake the start of a new message.
