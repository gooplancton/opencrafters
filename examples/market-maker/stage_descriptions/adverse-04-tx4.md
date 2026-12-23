In this stage, you'll meet informed customers in a live market.

### When somebody knows something

Most of the time, these markets are like the ones you know. But now and then, somebody gets hold of important information. For the next 25 to 45 steps, the price moves steadily in one direction, and those who know about it trade in nearly every step, as long as your price is worth it for them. They always want the same thing: to buy, if the price is about to rise.

Your bookkeeping will show it clearly. The spread PnL looks great, because you trade a lot. But then the price moves against the position you've built up, and takes away far more than you earned.

Leaning alone doesn't save you. It assumes that customers come and go at random, so that a better price will soon bring in the opposite side. But here, nobody wants the opposite side, and the price keeps running away from you.

### Reading the flow

You don't know who's informed. But you see all customers in `trades`, even those who didn't trade with you. In normal times, buyers and sellers arrive in about equal numbers. So measure how one-sided the **order flow** has been lately. You know a good tool for that: the moving average from "Measure volatility" works here too. Update it once per step: count +1 for every buyer and -1 for every seller in `trades`, and feed in the sum. If nobody came, the sum is 0, so your number calms down in quiet times.

A few buyers in a row are nothing special, that's just chance. If you panic every time, you'll miss a lot of good business. Print your number in a market without informed customers, to get a feeling for what's normal.

### What to do about it

Once you believe that informed customers are buying, which of your two quotes is dangerous? And what about the other one? You could move your quotes, widen them, or not quote on one side at all. Real market makers use all three.

### Tests

The tester will run the `trade` command in 30 markets. To pass, you must earn at least **800** cents per market on average. Fixed quotes usually lose more than 1,000.

The tester also shows how many of your trades were with informed customers.

### Notes

- The position limit is 40.
- The price itself gives a hint as well: in these phases it moves in one direction for a long time. You can use that instead of the flow, or combine both.
- Don't use anything that only works here. The markets of all the previous stages are tested again.
