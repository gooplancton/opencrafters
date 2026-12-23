In this stage, you'll turn the output of a language model into text.

### Tokens

A model doesn't read letters or words. It reads **tokens**: pieces of text that have been given a number, their **id**. A token can be a whole word, part of a word, a space, or a single byte. nanochat knows 65,536 of them. It reads `The capital of France is` as five tokens:

| Token | `The` | ` capital` | ` of` | ` France` | ` is` |
|---|---|---|---|---|---|
| Id | 449 | 3460 | 281 | 4181 | 309 |

The space belongs to the token after it. That way, most words need no separate token for the space before them.

### The token files

Each model directory has two files about tokens. `tokenizer.txt` has one line per token. The first line is token 0, the second is token 1, and so on. The bytes of the token are in hexadecimal:

```
00
01
...
2074
2061
6865
```

`2074` are the bytes `0x20` and `0x74`: a space and a `t`.

`special_tokens.json` contains tokens that don't stand for text. They mark where a message starts or ends, for instance:

```json
{
  "<|bos|>": 65527,
  "<|user_start|>": 65528
}
```

### Tokens are bytes

A token is a sequence of bytes, not of characters. In UTF-8, characters such as `é`, `東` or `🙂` take 2 to 4 bytes, which can be spread over several tokens. A single token can therefore be invalid UTF-8. Only after you've put all the bytes together do you have valid text.

### Tests

The tester will run your program with a list of token ids:

```bash
$ ./your_program.sh decode /tmp/opencrafters-llm/dc3/01-model 72 474 111 44 881 33
Hello, world!
```

Print the text, followed by a newline. For a special token, print its name, such as `<|bos|>`.

### Notes

- Write the bytes to standard output as they are, without decoding each token on its own.
- The small models have fewer tokens than the real one, and other ids for the special tokens. Always read them from the files.
