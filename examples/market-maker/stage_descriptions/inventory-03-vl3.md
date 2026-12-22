Volatility was a given number in the last stage. In reality nobody tells you, and it changes all the time. In this stage, you'll measure it.

### From price moves to volatility

Volatility is the typical size of a price move. You can't simply take the average of the moves, since the ups and downs would cancel each other out. So square them first, take the average of the squares (the **variance**), and then the square root.

### Forgetting the past

An average over the entire day would react far too slowly when the market gets nervous. An average over the last 5 moves would jump around. A common solution is an **exponentially weighted moving average** (EWMA). With every new move, the old estimate loses a little of its weight:

```
variance = decay * variance + (1 - decay) * move²
```

With a `decay` of 0.94, the last move counts for 6%, the one before it for 5.6%, and so on. A smaller decay forgets faster. There's no list of old prices to keep: the previous variance contains everything.

The first move has no previous variance. Use its square as the starting value.

### Tests

The tester will run your program with the `volatility` command:

```bash
$ ./your_program.sh volatility
> {"type": "start", "decay": 0.94}
< {}
> {"type": "price", "price": 100.0}
< {"volatility": null}
> {"type": "price", "price": 102.0}
< {"volatility": 2.0}
> {"type": "price", "price": 101.0}
< {"volatility": 1.954}
```

One price alone isn't a move, so there's no volatility yet. Results may differ by up to 0.001. A new `start` forgets everything.

### Notes

- Some texts use returns, the moves in percent. In this challenge, moves are in cents.
- The same kind of average works for anything that changes over time, not only for volatility.
