Welcome to the market maker challenge! A **market maker** is a trader who always offers to buy **and** to sell. Thanks to them, everybody else can trade at any moment, without having to wait for somebody who wants the opposite. That service is called **liquidity**, so market makers are also known as liquidity providers. In return they buy a little cheaper than they sell.

You'll build one, step by step, and let it loose in simulated markets. In this stage, you'll read the most basic piece of information there is: the order book.

### The order book

An exchange collects everybody's offers in an **order book**:

```
         price   size
          103     200
asks      102      50     <- best ask: the cheapest offer to sell
          101       -
bids      100      80     <- best bid: the highest offer to buy
           99     300
```

- A **bid** is an offer to buy. The **best bid** is the highest one, because a seller wants the most money.
- An **ask** is an offer to sell. The **best ask** is the lowest one.
- The **spread** is the difference between the two: here 102 - 100 = 2.
- The **mid price** is the point halfway between them: here 101. It's the simplest answer to the question "what is this worth?".

All prices in this challenge are in **cents**. The size is the number of units on offer.

### Tests

The tester starts your program with a command, here `book`. Then it sends messages to your program's stdin, one JSON object per line. Your program must answer **every** message with exactly one line of JSON on stdout:

```bash
$ ./your_program.sh book
> {"type": "snapshot", "bids": [[100, 80], [99, 300]], "asks": [[102, 50], [103, 200]]}
< {"bid": 100, "ask": 102, "mid": 101.0, "spread": 2}
```

(`>` marks what the tester sends, `<` is your answer. Neither is part of the message.)

Bids and asks are lists of `[price, size]`. In this stage, there's always at least one of each.

### Notes

- Your program must keep running and answer until its input ends.
- Always flush stdout after a reply, or the tester will wait forever. The starter code does this for you.
- Messages may contain fields you don't need yet, and your replies may contain extra fields too. In this whole challenge, both are ignored.
- Later stages add more commands. Keep the old ones working: the tester still checks them.
