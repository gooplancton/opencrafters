In this stage, your program will learn to run a quantized model.

### Multiplying with small integers

You could convert the weights back to floats when you load them. Then everything would work as before, but the memory would be full again. It's better to keep the bytes, and convert them only at the moment they're used.

The scale doesn't have to be applied to every single weight. All weights in a row share it, and each row gives one number of the result:

```
result = (q0*scale)*x0 + (q1*scale)*x1 + ...
       = scale * (q0*x0 + q1*x1 + ...)
```

So multiply with the plain integers, and apply the scale once at the end.

### Embeddings

Embeddings are different: here you need a whole row of the matrix. But what's the next thing that happens to it? Think about what a scale means to that step.

### Tests

The tester will run `generate` with quantized models:

```bash
$ ./your_program.sh generate /tmp/opencrafters-llm/qr2/02-quantized 12 'The capital of'
```

The command stays the same. Your program has to notice that the model is quantized. The text has to match, and it can differ from that of the original model.

Then the tester uses a larger model with 86 million weights, and measures the memory of your program. With 32-bit floats, the weights alone would take 343 MB. Your program may use at most 257 MB for everything.

### Notes

{{#lang_is_python}}
- NumPy multiplies integers with floats very slowly, because it has no optimized code for that. Convert a block of rows to 32-bit floats, multiply, and throw it away. How many rows at a time is a trade-off between speed and memory.
- `@` between integer arrays gives integers, which overflow. Always convert at least one side first.
{{/lang_is_python}}
{{#lang_is_rust}}
- Inside the loop, convert each byte to `i8`, and then to `f32`. The compiler turns this into fast SIMD code if the loop looks like the one for floats.
{{/lang_is_rust}}
- Try it with the real model: quantize it, and chat with it. The file shrinks from 1.1 GB to 0.6 GB, and in memory the weights go from 2.2 GB to 0.6 GB.
