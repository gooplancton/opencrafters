In this stage, you'll build your own version of **FlashAttention**: attention for one head, from queries, keys and values to the result, without storing the scores.

### Everything in tiles

So far, the scores came from outside. Now the kernel computes them itself, a few at a time, and uses them right away. Each score is needed for a moment only, and then it's forgotten.

As in the matrix multiplication, reading from GPU memory is the slow part. All queries need the same keys and values. So the block shares them:

- One block handles 16 queries, one for each thread.
- It goes through the keys and values in tiles of 16 tokens. The threads load a tile into shared memory together, and wait for each other. This time, each thread loads a whole token: all `d` numbers of its key and of its value.
- Then each thread computes the scores of its query with the 16 keys of the tile, and adds the 16 values to its running sums, as in the last stage.
- After waiting again, the block loads the next tile.

```
keys and values:   [ 0-15 ][ 16-31 ][ 32-47 ] ...
                      |
                      v
shared memory:     [ one tile ]  <- 16 threads, each with its own query, best, top and bottom
```

The memory for this doesn't depend on the length of the text at all. This makes attention for very long texts possible, and on a GPU it's also faster, even though it computes exactly the same.

### The mask

Attention is causal: a token looks only at itself and at earlier ones. With tiles, that's more than a rule. It's work you can skip. Once a tile is entirely in the future for all queries of a block, the block is done.

### Tests

Add this function to `gpu/kernels.cu`:

```cpp
extern "C" void flash_attention(const float *q, const float *k, const float *v, float *out, int n, int d)
```

`q`, `k`, `v` and `out` have `n` rows, one for each token, with `d` numbers each. The queries and keys are already rotated and normalized. For each token, `out` is the average of the values up to that token, using the softmax of `score = (q · k) / sqrt(d)` as weights. `d` is at most 128.

The tester uses up to 700 tokens. When the kernels run on the CPU, it also checks how much GPU memory you reserve. Room for the inputs and the output is fine, with half as much on top. All scores together wouldn't fit.

### Notes

- Every thread of a block has to reach every barrier, even if its own query has nothing to do in this tile, or doesn't exist because `n` isn't a multiple of 16.
- The size of a shared array has to be a constant too. Make room for the largest `d`.
- Two loops are inside each other here: over the tiles, and over the tokens in the tile. The mask applies to both.
- If you want to continue: use `flash_attention` in your model, one call per head, and compare the speed for long texts. This needs a version that also accepts the keys and values from the cache.

Congratulations! You've built a language model from the bytes in a file up to the kernels on a GPU. The programs that run the large models do the same things, only with more of everything.
