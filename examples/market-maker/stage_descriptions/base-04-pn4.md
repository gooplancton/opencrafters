In this stage, you'll do the bookkeeping: what do you own, and how much have you made?

### Position and cash

When somebody accepts one of your offers, that's a **fill**. Two numbers describe where you stand afterwards:

- Your **position** (or inventory) is how many units you own. If you sell more than you have, it becomes **negative**. That's called being **short**: you owe units, and have to buy them back at some point. Being **long** is the opposite. Market makers do both all the time.
- Your **cash** is the money you've received minus the money you've paid. It starts at 0, and may be negative too.

### Profit and loss

After buying one unit for 100, your cash is -100. Have you lost money? No, you own something in return. To find your profit, value the position at the current price. This is called **marking to market**:

```
pnl = cash + position * price
```

**PnL** is short for "profit and loss". It works for short positions as well: the position is negative, so a rising price costs you money.

### Tests

The tester will run your program with the `pnl` command. There are two kinds of messages:

```bash
$ ./your_program.sh pnl
> {"type": "price", "price": 100.0}
< {"position": 0, "cash": 0, "pnl": 0.0}
> {"type": "fill", "side": "buy", "price": 98, "size": 10}
< {"position": 10, "cash": -980, "pnl": 20.0}
> {"type": "price", "price": 97.0}
< {"position": 10, "cash": -980, "pnl": -10.0}
```

- `price` is the new market price. The first message is always one of these.
- `fill` is a trade of yours. `side` is what **you** did: `buy` or `sell`.

### Notes

- A fill doesn't change the market price. Always use the one from the last `price` message.
