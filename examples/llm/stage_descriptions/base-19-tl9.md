In this stage, you'll give the model its first tool: a calculator.

### Models can't calculate

A language model writes the result of 47 * 183 the same way as everything else: by guessing the next token. For large numbers it's usually wrong. But it can recognize **when** a calculation is needed, and write it down. The rest is a job for a program.

nanochat has learned to put calculations between two special tokens:

```
so it travels <|python_start|>60*2.5<|python_end|>
```

It can't run them, though. That's up to you.

### Tool use

When the model generates `<|python_end|>`:

1. Take the text between `<|python_start|>` and `<|python_end|>`, and calculate the result.
2. Add the result to the conversation, as if the model had written it: `<|output_start|>`, the tokens of the result, and `<|output_end|>`.
3. Let the model continue.

```
<|python_start|>60*2.5<|python_end|><|output_start|>150<|output_end|>150 miles.
```

The model reads the result like any other text, and uses it in its answer. The tools of large chatbots, such as web search or running code, work in the same way: the model writes down what it wants, a program does it, and the result becomes part of the text.

### The calculator

- It has to support `+`, `-`, `*`, `/`, parentheses, decimal numbers and spaces. `*` and `/` come before `+` and `-`.
- Print whole numbers without a decimal point (`18`, not `18.0`), and others as they are (`3.5`). Computers get tiny errors in calculations like 0.1 + 0.2, so round to about 8 digits after the decimal point.
- Remove commas from the text first. The model likes to write `1,000`.
- If something isn't a valid calculation, or divides by zero, add nothing, and let the model continue.

### Tests

The tester will use models that were built to ask for a calculation:

```bash
$ printf 'Calculate\n' | ./your_program.sh chat /tmp/opencrafters-llm/tl9/01-scripted 60
 the<|python_start|>58+71<|python_end|><|output_start|>129<|output_end|> of
```

Print everything, including the special tokens and the result.

### Notes

- The tokens you add have to go through the model too, or they'd be missing from the cache.
- They also count towards the maximum number of tokens for the reply, just like the model's own.
{{#lang_is_python}}
- Don't use `eval`. The text comes from a model that anyone can talk to, and `eval` would run any Python code in it.
{{/lang_is_python}}
- If you haven't written a calculator before, look up **recursive descent**: one function each for sums, products and single numbers, which call each other.
