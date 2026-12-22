In the previous stage, you had to guess how far to move your quotes. In 2008, Marco Avellaneda and Sasha Stoikov published a formula for it. Most of today's market making models are based on theirs. In this stage, you'll implement it.

### The ingredients

| Name        | Symbol | Meaning                                                                             |
|-------------|--------|-------------------------------------------------------------------------------------|
| `mid`       | s      | the mid price                                                                       |
| `position`  | q      | what you own, negative if you're short                                              |
| `sigma`     | σ      | the **volatility**: how much the price typically moves in one step                  |
| `kappa`     | κ      | how quickly customers disappear with distance, as in "Your first market"            |
| `gamma`     | γ      | your **risk aversion**: 0 means that you don't care about risk at all               |
| `time_left` | τ      | the number of steps until trading ends                                              |

### The reservation price

First, what is the stock worth **to you**? If you already own a lot, one more unit is a burden, so you'd only take it at a discount. This personal value is called the **reservation price** (or indifference price):

```
r = s - q·γ·σ²·τ
```

The correction grows with your position, with your fear of risk, with the volatility, and with the time you may have to hold on to the position. Your quotes are centered on `r`, not on the mid price. That's the leaning from the previous stage, with a reason for its size.

### The half spread

Then, how far from there do you quote?

```
half = γ·σ²·τ / 2  +  ln(1 + γ/κ) / γ
```

The first part is a compensation for risk. The second one is about customers: if you don't care about risk (γ is almost 0), it becomes 1/κ. Does that look familiar?

`ln` is the natural logarithm, `math.log` in Python.

### Tests

The tester will run your program with the `model` command:

```bash
$ ./your_program.sh model
> {"mid": 10000.0, "position": 5, "gamma": 0.01, "sigma": 2.0, "kappa": 0.1, "time_left": 100}
< {"reservation": 9980.0, "bid": 9968.469, "ask": 9991.531}
```

Don't round to the tick size here. Results may differ by up to 0.01.

### Notes

- Try to follow the example by hand first: γ·σ²·τ is 4.
- It's your choice whether to use this model in `trade`. In the markets of this challenge, your last position is simply valued at the market price, so there's no rush at the end. Many people then use a constant instead of `time_left`.
