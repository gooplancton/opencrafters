Time to trade! In this stage, your program will quote in a running market, and has to make money.

### The market

You're a market maker on a small trading venue. The same stock is also traded on a big exchange, and its order book tells you what the stock is worth at the moment. You can't trade on the big exchange, only watch it.

Time passes in steps. In each step:

1. You get a `tick` message with the latest prices, and reply with your bid and your ask.
2. Customers arrive and look at your quotes. Each of them trades **one unit**, if your price is good enough for them.
3. The price moves a little, up or down at random.

You find out in the next `tick` who traded with you.

### How far away should you quote?

Every customer has a limit. Some accept a price that's far from the real value, because they're in a hurry, but most don't. The chance that a customer accepts a quote at a distance `d` from the value is:

```
chance = e^(-kappa * d)
```

You get `kappa` when a market starts. Here it's 0.1:

| Distance          | 0    | 5   | 10  | 20  | 40  |
|-------------------|------|-----|-----|-----|-----|
| Chance of a trade | 100% | 61% | 37% | 14% | 2%  |

Close quotes trade often, but earn little each time. Distant ones earn a lot, but hardly ever trade. What you earn on average per customer is the distance times the chance. Which distance makes that as large as possible? You can find it with a bit of calculus, or by trying a few numbers. `kappa` will change in later stages, so look for a rule rather than a number.

### Tests

The tester will run your program with the `trade` command:

```bash
$ ./your_program.sh trade
> {"type": "start", "market": 1, "steps": 400, "kappa": 0.1, "tick": 1, "fee": 0, "limit": 1000}
< {}
> {"type": "tick", "time": 0, "bid": 10000, "ask": 10002, "bid_size": 90, "ask_size": 110, "fills": [], "trades": []}
< {"bid": 9980, "ask": 10022}
> {"type": "tick", "time": 1, "bid": 10002, "ask": 10004, "bid_size": 52, "ask_size": 148, "fills": [{"side": "sell", "price": 10022}], "trades": ["buy"]}
< {"bid": 9982, "ask": 10024}
```

- `bid`, `ask`, `bid_size` and `ask_size` are the best offers on the big exchange.
- `fills` are your own trades since the last tick, each for one unit. `side` is what **you** did.
- `trades` has one entry for every customer who arrived, with what **they** wanted to do. It includes those who didn't like your price and went elsewhere. You'll use it later.

Your quotes must be whole numbers and multiples of `tick`, and the bid must be lower than the ask. Use `null` for a side you don't want to quote.

There are 20 markets, one after another in the same process. A `start` message begins a new one, in which your position is 0 again. After the last step, your remaining position is valued at the current price. To pass:

- you must earn at least **900** cents per market on average, and
- you must quote on both sides in at least 80% of all steps. Being there all the time is a market maker's job, and exchanges check it.

The results are compared with those of a very simple market maker, which quotes at a fixed distance around the mid price:

```
Average per market                   You  Fixed quotes
Profit                             1,341         1,508
  earned from the spread           1,368         1,457
  from price moves                   -27            50
Risk (standard deviation)            123           407
```

You know the two parts of the profit from the previous stage. The **standard deviation** says how much the result differs from one market to the next. In this stage, it's fine if yours is as high as that of the fixed quotes.

### Notes

- `trade` replies to `start` too. An empty object is fine.
- Ignore `fee` and `limit` for now. You'll need them in later stages.
- The markets are random and different every time, but there are enough of them that luck hardly matters.
- Every later market uses the same command, and this one has to keep working. So you'll improve one strategy, instead of writing a new one each time.
