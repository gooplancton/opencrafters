Order books change thousands of times per second, so exchanges don't send the whole book every time. In this stage, you'll keep your own copy up to date.

### Levels

All offers at the same price form a **level**. After the first `snapshot`, you'll get a message whenever a level changes:

```json
{"type": "level", "side": "bid", "price": 101, "size": 40}
```

- `size` is the **new** total size at that price, not the difference.
- A size of **0** means that nothing is left there: the level disappears.
- The price may be new, and it may be better than the best one so far.

If the best bid disappears, the next one takes its place. That's why you need the entire book, not only its top.

### Tests

The tester uses the `book` command again. Every message, whether `snapshot` or `level`, gets the same reply as in the previous stage:

```bash
$ ./your_program.sh book
> {"type": "snapshot", "bids": [[100, 80], [99, 300]], "asks": [[102, 50]]}
< {"bid": 100, "ask": 102, "mid": 101.0, "spread": 2}
> {"type": "level", "side": "bid", "price": 101, "size": 40}
< {"bid": 101, "ask": 102, "mid": 101.5, "spread": 1}
> {"type": "level", "side": "ask", "price": 102, "size": 0}
< {"bid": 101, "ask": null, "mid": null, "spread": null}
```

When one side is empty, its best price is `null`, and so are `mid` and `spread`.

### Notes

- A new `snapshot` replaces everything you know.
- Sometimes a level that doesn't exist is set to 0. Ignore that.
- In Python, `None` becomes `null` in JSON.
