You made 500 today. Were you good, or lucky? In this stage, you'll find out.

### Two sources of profit

A market maker's profit has two parts:

- **Spread PnL**: when you buy below the market price, or sell above it, you earn the difference right away. That's your pay for providing liquidity.
- **Inventory PnL**: while you own something, its price moves. You gain or lose, although you didn't do anything.

Continuing the example from the previous stage:

| Event                       | Spread PnL         | Inventory PnL     | Total |
|-----------------------------|--------------------|-------------------|-------|
| the price is 100            | 0                  | 0                 | 0     |
| you buy 10 at 98            | +20 (10 x 2)       | 0                 | 20    |
| the price falls to 97       | +20                | -30 (10 x -3)     | -10   |

The two always add up to your total profit. This is called **PnL attribution**, and trading firms do it every day. A market maker wants a steady spread PnL, and an inventory PnL that's close to 0. If most of your profit comes from inventory, you aren't making markets, you're betting.

### Tests

The tester will run your program with the `attribution` command. The messages are the same as for `pnl`:

```bash
$ ./your_program.sh attribution
> {"type": "price", "price": 100.0}
< {"pnl": 0.0, "spread_pnl": 0, "inventory_pnl": 0}
> {"type": "fill", "side": "buy", "price": 98, "size": 10}
< {"pnl": 20.0, "spread_pnl": 20.0, "inventory_pnl": 0}
> {"type": "price", "price": 97.0}
< {"pnl": -10.0, "spread_pnl": 20.0, "inventory_pnl": -30.0}
```

### Notes

- Spread PnL can be negative: some of the fills are at bad prices.
- Your code from the previous stage calculates the total in a different way. That's a good check: the parts must add up to it.
