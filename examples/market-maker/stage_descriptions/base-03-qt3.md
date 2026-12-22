In this stage, you'll make your first offers. A bid and an ask together are called a **two-sided quote**.

### How a market maker earns money

Suppose something is worth 100. You offer to buy at 98 and to sell at 102. When a seller comes along and later a buyer, you've bought at 98 and sold at 102. You own as much as before, and have 4 more in your pocket.

The distance between the fair price and each of your prices is called the **half spread**: here it's 2. A larger one earns more per trade, but fewer people will want to trade with you.

### Tick size

You can't choose just any price. Every market has a **tick size**, and all prices must be a multiple of it. With a tick size of 5, there's 95, 100 and 105, but nothing in between.

If your ideal price isn't on that grid, round it so that you never earn **less** than your half spread. Think about which direction that is for each side.

### Tests

The tester will run your program with the `quote` command:

```bash
$ ./your_program.sh quote
> {"fair": 100.5, "half_spread": 2.0, "tick": 1}
< {"bid": 98, "ask": 103}
> {"fair": 1000.0, "half_spread": 10.0, "tick": 5}
< {"bid": 990, "ask": 1010}
```

### Notes

- A price that's already on the grid must stay where it is.
- Rounding a price to a multiple of the tick size is the same as rounding `price / tick` to a whole number, and multiplying by `tick` again.
