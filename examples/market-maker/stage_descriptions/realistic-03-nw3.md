In this stage, you'll deal with news: company results, interest rate decisions, unemployment figures. The time of the announcement is known in advance, but not what it will say.

### What happens

When the news comes out, the price jumps by 30 to 70 cents, up or down, within a single step. Customers with a fast connection see it before you can change your quotes, and trade at your old price. They're buying from you if the price jumps up, and selling to you if it jumps down. In both cases, you're on the wrong side.

This is called being **picked off**, and your quotes were **stale**. No spread that customers would normally accept can protect you from it.

After that, the market stays nervous: for 15 steps, the price moves are three times as large as usual.

### The countdown

In these markets, `tick` messages have another field:

- `"news_in": 3`: an announcement comes out in 3 steps.
- `"news_in": 0`: it comes out **during this step**. The quotes in your reply are the ones the fast customers will see.
- `"news_in": null`: there's nothing in the next 10 steps.

Ask yourself what your quotes earn during the step of the announcement, and what they can lose. Also think about the position you own at that moment: it's a bet on the news, whether you want it or not.

### Tests

The tester will run the `trade` command in 30 markets with an announcement about every 40 steps. To pass, you must earn at least **800** cents per market on average.

### Notes

- The position limit is 40.
- Not every market has announcements. In the others, the field is missing.
- You can use your volatility estimate for the nervous phase after the news. It isn't necessary to pass, but it lowers your risk.
