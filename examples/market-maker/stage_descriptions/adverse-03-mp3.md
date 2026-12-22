In this stage, you'll estimate the value of the stock more precisely. That's the simplest protection against being taken advantage of.

### When the mid price is wrong

Until now, the spread on the big exchange was small, so the mid price was good enough. Now it's 24 cents wide:

```
ask   10024    size  20
bid   10000    size 180
```

The mid price is 10012. But look at the sizes. There are a lot of buyers, and hardly any sellers. The next few buyers will use up the offer at 10024, and then the price goes up. So the stock is probably worth more than 10012.

If you quote around the mid price anyway, your ask is too cheap. Customers will happily buy from you, and avoid your bid. You're trading at the wrong price without any informed customers: a bad estimate is enough.

### The microprice

The **microprice** is an average of the best bid and the best ask, weighted by their sizes:

```
microprice = (bid * ask_size + ask * bid_size) / (bid_size + ask_size)
```

Note that they're crosswise: the **bid** is multiplied by the size of the **ask**. A large bid pulls the price toward the ask. In the example, the result is 10021.6. If both sizes are the same, it's the mid price.

### Tests

First, the tester will use the `book` command. The replies need one more field, `microprice`, which is `null` when one side is empty:

```bash
$ ./your_program.sh book
> {"type": "snapshot", "bids": [[100, 80]], "asks": [[102, 20]]}
< {"bid": 100, "ask": 102, "mid": 101.0, "spread": 2, "microprice": 101.6}
```

Then it will run `trade` in 25 markets with a wide spread. To pass, you must earn at least **400** cents per market on average. Fixed quotes around the mid price earn about nothing.

### Notes

- In these markets, `kappa` is 0.2: customers are pickier.
- In this simulation, the sizes are always a reliable hint. Real order books are noisier, and some traders place large orders only to fool programs like yours. That's called spoofing, and it's illegal.
