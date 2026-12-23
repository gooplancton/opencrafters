Trading isn't free. In this stage, you'll take the exchange's fees into account.

### Makers and takers

In every trade, one side was there first, with an offer in the order book: the **maker**. The other one came and accepted it: the **taker**. Exchanges usually charge them different fees. As a market maker, you're almost always the maker.

Some exchanges even **pay** makers, to attract liquidity. That's called a **rebate**, and in this challenge it's a negative fee.

Fees are small, but so is what you earn per trade. If you make 5 cents per trade before a fee of 6, you're losing money, and the more you trade, the more you lose.

### Quoting with fees

You pay the fee for every trade, for buying **and** for selling. The half spread is now what you want to have left **after** the fee, on each side.

### Tests

First, the tester will use the `quote` command, with a `fee` for every unit traded:

```bash
$ ./your_program.sh quote
> {"fair": 1000.0, "half_spread": 10.0, "tick": 5, "fee": 3}
< {"bid": 985, "ask": 1015}
> {"fair": 100.0, "half_spread": 2.0, "tick": 1, "fee": -0.5}
< {"bid": 98, "ask": 102}
```

The messages of the earlier stage have no `fee`, and must still work.

Then it will run `trade` in 30 markets with a fee of 6, a tick size of 5, and a `kappa` of 0.2. The `start` message contains all three numbers. To pass, you must earn at least **160** cents per market on average, after fees.

### Notes

- The position limit is 40.
- Compare your number of trades with that of the fixed quotes, which ignore the fee. Trading less can be worth more.
- The larger tick size matters as well: you can't choose your prices as precisely as before.
