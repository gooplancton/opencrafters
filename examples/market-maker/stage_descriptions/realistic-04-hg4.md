Leaning gets rid of a position only when the right customers show up. In this stage, you'll remove the risk without them.

### Hedging

There's now a second instrument, a **future** on an index that contains your stock. You can trade it at any time. When the stock moves, the future usually moves as well, though not by the same amount.

So if you own the stock and fear that it will fall, sell the future. If both fall, you lose with one, and win with the other. That's a **hedge**: a position that's meant to lose when your main position wins, and the other way around. You give up the luck, and keep the spread.

### The hedge ratio

How many futures do you need for each unit of stock? The one that leaves the least risk is:

```
         covariance(stock moves, future moves)
ratio = ---------------------------------------
              variance(future moves)
```

The **covariance** says how much two things move together. With the moves `s₁, s₂...` of the stock, the moves `f₁, f₂...` of the future and their averages `s̄` and `f̄`:

```
covariance = average of (sᵢ - s̄)·(fᵢ - f̄)
variance   = average of (fᵢ - f̄)²
```

A ratio of 2 means: when the future moves by 1, the stock typically moves by 2. This is also the slope of the line you get from a linear regression, and finance people call it **beta**.

### Tests

First, the tester will use the `hedge-ratio` command. It sends the **prices** of both, so calculate the moves first:

```bash
$ ./your_program.sh hedge-ratio
> {"stock": [100.0, 102.0, 101.0, 105.0], "future": [50.0, 51.0, 50.5, 52.5]}
< {"ratio": 2.0}
```

Then it will run `trade` in 30 markets. Now `tick` messages contain the price of the `future`, and your reply has one more field, `hedge`:

```bash
> {"type": "tick", "time": 7, "bid": 10000, "ask": 10002, ..., "future": 10012.5}
< {"bid": 9990, "ask": 10010, "hedge": -6}
```

`hedge` is the number of futures you want to **have**, not the number you want to trade. It's a whole number, and negative if you want to be short. The tester buys or sells the difference immediately, at the price of the future. With `null`, or without the field, your position stays the same.

Every future you buy or sell costs `hedge_cost` cents, which is in the `start` message. To pass:

- you must earn at least 500 cents per market on average, and
- the futures must remove at least **25%** of your risk, compared with the same trades without them.

### Notes

- The position limit is 60.
- Nobody tells you the hedge ratio in `trade`. Collect prices from the beginning of a market, and calculate it yourself.
- Changing the hedge after every tiny change of your position gets expensive.
- In these markets, customers sometimes want to buy more than to sell for a long time, without knowing anything special. If your protection against informed customers is too nervous, you'll miss business here.
- If you hedge well, you can lean less. Try it.
- In markets without a future, `future` and `hedge_cost` are missing.
