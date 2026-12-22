So far, your customers traded for their own reasons, and knew no more than you. In this extension, some of them do. First, you'll build the tool that professionals use to notice it.

### Adverse selection

You sell a unit for 102 while the price is 100: a profit of 2, it seems. A minute later the price is 110. If that happens once, it was bad luck. If it happens again and again, your customers know something, and only trade with you when it's bad **for you**. This is called **adverse selection**. Such customers, and the trades they make, are called **informed** or **toxic**.

### Markouts

The spread PnL can't show this, since it only looks at the moment of the trade. A **markout** looks at the same trade a little later: what would you have earned per unit if you had closed the position after `h` steps?

```
bought:   markout = price at (time of the fill + h) - price of the fill
sold:     markout = price of the fill - price at (time of the fill + h)
```

`h` is called the **horizon**. Take the average over many fills, for several horizons:

| Horizon         | 0    | 1    | 5    | 20   |                                           |
|-----------------|------|------|------|------|-------------------------------------------|
| Good customers  | 10   | 10   | 10   | 10   | you keep what you earned                  |
| Toxic customers | 10   | 6    | -3   | -15  | the price keeps moving against you        |

### Tests

The tester will run your program with the `markout` command. It sends a `price` for every time step, your `fill`s, and from time to time asks for a `report`:

```bash
$ ./your_program.sh markout
> {"type": "price", "time": 0, "price": 100}
< {}
> {"type": "fill", "time": 0, "side": "sell", "price": 102}
< {}
> {"type": "price", "time": 1, "price": 105}
< {}
> {"type": "report", "horizon": 0}
< {"fills": 1, "markout": 2.0}
> {"type": "report", "horizon": 1}
< {"fills": 1, "markout": -3.0}
> {"type": "report", "horizon": 5}
< {"fills": 0, "markout": null}
```

`fills` is the number of fills that are old enough: the price at the end of the horizon must be known already. `markout` is their average.

### Notes

- Every fill is for one unit, and there can be several reports in a row.
