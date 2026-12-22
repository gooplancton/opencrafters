Your market maker earns money, but look at its largest position. It buys and sells at random, so the position wanders off, and then every price move costs or earns a lot. In this stage, you'll get that under control.

### Inventory risk

Suppose you own 15 units, and the price falls by 50. That's a loss of 750, about half of what you'd earn from the spread in an entire market. The price is just as likely to rise, so on **average** this costs nothing. But a firm that can go bankrupt by bad luck isn't a good business. Professionals look at profit **and** risk.

### Leaning

You can't force customers to buy from you, but you can make it attractive. Up to now, your quotes were centered on the fair price. Move that center, depending on your position, and one side becomes a better deal than the other:

```
                 bid          fair          ask
position 0       |-------------+-------------|
your position?      ... where should the quotes go?
```

This is called **skewing** or leaning. Think about which customers you want to attract when you own too much, and in which direction your quotes need to move for that. And what if you're short?

How far to move is up to you. If it's too little, the position still grows. If it's too much, you give away what you earned.

### Position limit

Trading firms also have hard limits. In this stage, `limit` in the `start` message is 20: your position must **never** be more than 20 or less than -20. When you get close, stop quoting on the side that would make it worse, by sending `null`.

Be careful: more than one customer can arrive in the same step, and you only find out afterwards.

### Tests

The tester will run the `trade` command in 30 markets with much larger price moves than before. To pass:

- you must earn at least 900 cents per market on average,
- your risk (standard deviation) must be at most **half** of that of the fixed quotes, and
- your position must never exceed the limit.

### Notes

- You already know how to calculate your position: add up your fills. Set it back to 0 at every `start`.
- Your profit may be a bit lower than that of the fixed quotes. That's the price of safety, and it's a good deal.
