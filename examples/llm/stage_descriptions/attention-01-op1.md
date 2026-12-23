In this extension, you'll make attention itself fast. It builds on the GPU extension.

### The trouble with long texts

Attention compares every token with every earlier one. For 1,000 tokens that's a million scores, and for 100,000 tokens it's 10 billion: 40 GB for a single head. For years, that was the reason why models could only handle short texts. **FlashAttention** solved it in 2022, with a simple idea: never store the scores.

### Softmax in one pass

Your softmax goes through each row several times: once for the maximum, once for the sum, once to divide. So the row has to be stored somewhere. In this stage, you'll do everything in one pass, and then forget each score.

For a query, attention computes this from the scores `s` and the values `v`:

```
result = (exp(s0)*v0 + exp(s1)*v1 + ...) / (exp(s0) + exp(s1) + ...)
```

Without the maximum, that would only take two running sums, one above the line and one below. But you need the maximum, because `exp(400)` is infinity as a 32-bit float.

So work with the **largest score so far**, `best`. Both sums are kept as if `best` had been subtracted from all scores:

```
top    = exp(s0 - best)*v0 + exp(s1 - best)*v1 + ...
bottom = exp(s0 - best)    + exp(s1 - best)    + ...
```

When a new score is larger than `best`, both sums were computed with the wrong number. But you don't have to go back. `exp(s - new)` is the same as `exp(s - best) * exp(best - new)`, so a single factor corrects everything that's already in the sums.

### Tests

Add this function to `gpu/kernels.cu`:

```cpp
extern "C" void weighted_sum(const float *scores, const float *values, float *out, int queries, int n, int d)
```

- `scores` has `queries` rows with `n` scores each.
- `values` has `n` rows, each with `d` numbers. All queries use the same values.
- `out` has `queries` rows with `d` numbers: for each query, the average of the values, using the softmax of its scores as weights.

`d` is at most 128. One thread per query is a good way to split the work. Some of the scores are around 400 and some around -300, and some rows are sorted, so that every score is a new maximum.

### Notes

- What's a good value for `best` before the first score? Check what your formulas give for it.
- The size of a normal array in a kernel has to be a constant: `float top[128];`
