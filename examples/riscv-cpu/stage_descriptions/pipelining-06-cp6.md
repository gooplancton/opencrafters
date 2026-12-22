In the final stage, you'll connect your predictor to the pipeline, and measure how fast your CPU really is.

### Cycles per instruction

A processor's speed is its clock frequency divided by its **CPI**, the average number of cycles per instruction. A perfect pipeline has a CPI of 1. Yours loses cycles to load-use stalls, which are up to the compiler, and to taken branches, which are up to you.

### Predict, then verify

- In **IF**, the next `pc` is `predict_target` if `predict_taken` is 1, otherwise `pc + 4`.
- Carry the predicted next `pc` along with the instruction to EX.
- In **EX**, compute where the instruction really goes: `pc + 4`, or the target if it's a taken branch or a jump. If that's **not** what was predicted, flush and correct the `pc`, just as in the "Flushing" stage.
- Update the predictor for every valid branch, `jal` and `jalr` in EX.

Flushing is no longer about taken branches, but about wrong predictions. A predicted taken branch that isn't taken needs a flush as well, back to `pc + 4`. And a `jalr` can be predicted as taken, but to the wrong target: a function that's called from two places returns to two places.

### Tests

The tester runs a benchmark with nested loops, the five C programs, and a random loop. The results must be right, and the time within a budget:

```
Benchmark                    Instructions   Cycles    CPI   Budget
✓ Nested loops                      1,532    1,600   1.04    1,632
✓ CRC-32 of a string                  591      621   1.05      634
✓ Prime sieve up to 200             2,879    3,225   1.12    3,284
```

The budget is one cycle per instruction, plus 1 for each load-use stall, plus 2 for each branch or jump that the predictor from the previous stage gets wrong, plus 4 to fill the pipeline. On top of that, 2 cycles plus 2% of the instructions are tolerated.

### Notes

- Comparing the full next `pc` with the predicted one covers every case at once. There's no need to look at the kinds of misprediction separately.
- Predictions must never change the results, only the time. If a program gives wrong results now, look for an instruction on the wrong path that wasn't flushed.
- Where to go from here: caches, multiplication (the M extension), interrupts, or two instructions per cycle. Welcome to computer architecture!
