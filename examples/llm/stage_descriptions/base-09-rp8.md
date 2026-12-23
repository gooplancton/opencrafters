In this stage, you'll tell the model where each token is.

### Why positions matter

So far, a query doesn't depend on where the token is, but *"dog bites man"* and *"man bites dog"* are different. nanochat uses **rotary position embeddings** (RoPE): it rotates each head's numbers by an angle that depends on the position.

### Rotating a head

A rotation needs two numbers, the coordinates of a point. So the head, with `d` numbers, is cut into two halves `a` and `b`. Number `i` of `a` and number `i` of `b` form a pair:

```
angle = position / rope_theta^(i / (d / 2))        i = 0 ... d/2 - 1

a'[i] = a[i] * cos(angle) + b[i] * sin(angle)
b'[i] = b[i] * cos(angle) - a[i] * sin(angle)
```

`rope_theta` is a number in `config.json`, usually 10000. The angles are in radians.

Positions count from 0, so the first token isn't rotated at all. Pair 0 turns by one radian per token. Later pairs turn more and more slowly, like the hands of a clock: the fast ones tell neighbors apart, and the slow ones tell the start of a long text from its end.

The useful part comes in the next stage, when two rotated vectors are compared. Turning both by the same angle changes nothing, so the comparison only depends on how far apart the tokens are.

### Tests

The tester will run your program with a new command, `queries`, and a list of token ids:

```bash
$ ./your_program.sh queries /tmp/opencrafters-llm/rp8/01-model 17 300 5
0.7120 -0.0934 ...
...
```

It prints the same as `query-heads`, but with every head rotated by the position of its token. Rotate after you've cut the query into heads. `query-heads` stays as it is, without the rotation.

### Notes

- Other models pair the numbers differently, for example 0 with 1 and 2 with 3, or rotate in the other direction. The weights only work with the variant they were trained with.
- It makes no difference whether you normalize a head before or after you rotate it. A rotation changes the direction of a vector, but not its length.
