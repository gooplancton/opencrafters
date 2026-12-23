Your program is complete. In this stage, you'll run it with the real model.

### nanochat

[nanochat](https://github.com/karpathy/nanochat) is a project by Andrej Karpathy that trains a small ChatGPT clone from scratch, for about $100. It includes everything from the tokenizer to the chat. You'll use a published model that was trained with it:

| | |
|---|---|
| Weights | 561 million |
| Layers | 20 |
| Hidden size | 1280 |
| Heads | 10 |
| Tokens | 65,536 |
| Longest text | 2048 tokens |

Download it with the script in your repository (1.1 GB):

```bash
./download_model.sh
```

The model is stored in `~/.cache/opencrafters/models/`, outside your repository. If you want it somewhere else, set `OPENCRAFTERS_MODELS` to a directory, for the script and for the OpenCrafters server.

Then try it:

```bash
$ ./your_program.sh chat ~/.cache/opencrafters/models/nanochat-d20 200
What is the capital of Italy?
The capital of Italy is Rome.
How many people live there?
Rome has a population of around 11 million people.
```

As you can see, it knows what *there* means, and it's happy to make things up. For its size, it does quite well. Large models have a thousand times as many weights.

### Tests

The tester will have two short conversations with the model, and compare the replies word by word. In one of them, the model needs your calculator. Without it, it claims that 60 * 2.5 is 120.

```bash
$ printf 'What is the capital of Italy?\nHow many people live there?\n' | ./your_program.sh chat ~/.cache/opencrafters/models/nanochat-d20 40
```

Each conversation may take up to 100 seconds, including loading the model.

### Notes

- With 32-bit floats, the weights take 2.2 GB of memory.
- If it's too slow, find out where the time goes. For each new token, nearly all of it should be spent on multiplying one vector with large matrices. Is every core busy? Do you only multiply the last token with `lm_head`? Do you convert the weights only once?
- This stage also runs as a check when you push later stages, so keep the model.
- Be creative: ask for a poem, or combine `chat` with the sampling from earlier.

From here you can continue in any direction: watermarks hide a signature in what the model writes, speculative decoding makes the model faster, quantization makes it smaller, and the last two extensions bring it to the GPU.
