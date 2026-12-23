In this last stage, you're no longer alone. Three other market makers want the same customers.

### The competition

Customers go to whoever has the **best price**: the lowest ask if they're buying, the highest bid if they're selling. If several are the same, one of them is picked at random. If the best price isn't good enough for the customer, nobody trades.

Your competitors:

- **Fixed** always quotes at the same distance from the mid price.
- **Leaning** also takes its position into account.
- **Cautious** does the same, but with a wider spread.

The markets contain almost everything you've met so far: a rather wide spread on the big exchange, a small fee, informed customers, and news from time to time. Only the future is missing, so you can't hedge.

### Finding your price

When you were alone, the best distance only depended on the customers. Now there's something else: a slightly better price than the others gets you **all** the customers, and a slightly worse one gets you none. That's why competition between market makers makes trading cheaper for everybody.

But whoever goes too low earns nothing, or worse, wins exactly those customers that the others were glad to lose. This is called the **winner's curse**. So how low can you go? That depends on how well you know the fair price, and how well you protect yourself. A better model lets you quote closer without losing money. This is what market makers really compete on.

### Tests

The tester will run the `trade` command in 30 markets of 500 steps. You don't see your competitors' quotes. To pass:

- you must earn at least **700** cents per market on average, and
- you must earn more than each of the others.

```
Average per market                   You         Fixed       Leaning      Cautious
Profit                             1,107        -2,928          -412           -80
```

### Notes

- The position limit is 30.
- The table shows where your money comes from. If you have few trades, somebody else is cheaper. If the spread brings in a lot, but price moves take it away again, you're trading with the wrong customers.
- Change one thing at a time, and run the tests a few times before you believe that it's an improvement. The markets are random.
- Congratulations! You've built a market maker with the same basic parts as those of professional firms: a fair price, an inventory model, protection against toxic flow, and a hedge. It's tuned for a simulation, though. Real markets are much less friendly, so please don't let it loose on your savings.
