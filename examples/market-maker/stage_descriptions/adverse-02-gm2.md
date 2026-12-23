Why is there a spread at all, even between market makers who compete with each other? In 1985, Lawrence Glosten and Paul Milgrom gave a surprising answer: even one that wants no profit at all needs a spread, because of informed traders. In this stage, you'll calculate it.

### A small world

- A stock is worth either `high` or `low`. You don't know which, but you believe that `high` has a certain `probability`.
- A fraction of the customers is **informed**: they know the true value. They buy if it's `high`, and sell if it's `low`.
- All the others buy or sell at random, with a chance of 50% each.

You can't tell who is who.

### What a trade tells you

Say `high` is 110, `low` is 100, both are equally likely, and 20% are informed. Then somebody buys. How likely was that?

- If the value is `high`: all the informed ones buy, and half of the others: 0.2 + 0.8 / 2 = **0.6**
- If the value is `low`: only half of the others buy: 0.8 / 2 = **0.4**

So a buyer is a hint that the value is `high`. **Bayes' theorem** says how to update your belief: multiply the probability of each possibility by how well it explains what you saw, then divide by the sum, so that they add up to 1 again.

```
                        0.5 * 0.6
P(high | buy)  =  ---------------------  =  0.6
                  0.5 * 0.6 + 0.5 * 0.4
```

And if somebody sells instead? With a `high` value, only half of the others sell (0.4), and with a `low` value, all the informed ones do as well (0.6). So a sale makes `high` less likely:

```
                        0.5 * 0.4
P(high | sell)  =  ---------------------  =  0.4
                   0.5 * 0.4 + 0.5 * 0.6
```

The results 0.6 and 0.4 look just like the chances you started with. That's a coincidence: it only happens because both values were equally likely at first. After the first trade, they aren't anymore.

### Quotes without regret

Your ask only matters if somebody buys. So the right ask is what the stock is worth **given that somebody just bought it**. In the same way, the right bid is its value given that somebody just sold:

```
ask = value if P(high) is 0.6  =  0.6 * 110 + 0.4 * 100  =  106
bid = value if P(high) is 0.4  =  0.4 * 110 + 0.6 * 100  =  104
```

At these prices you break even: what you lose to the informed customers, you earn from the others. After each trade you've learned something, so both quotes move.

### Tests

The tester will run your program with the `informed` command:

```bash
$ ./your_program.sh informed
> {"type": "start", "high": 110, "low": 100, "probability": 0.5, "informed": 0.2}
< {"probability": 0.5, "bid": 104.0, "ask": 106.0}
> {"type": "trade", "side": "buy"}
< {"probability": 0.6, "bid": 105.0, "ask": 106.923}
```

`informed` is the fraction of informed customers, and `side` is what the **customer** did. Reply with your current probability of `high`, and the quotes for the next customer. Results may differ by up to 0.01.

### Notes

- Before you run the tests, think about what the quotes should be if nobody is informed.
- Watch what happens to the spread when a dozen customers in a row buy. Once everybody knows the value, there's nothing left to be afraid of.
