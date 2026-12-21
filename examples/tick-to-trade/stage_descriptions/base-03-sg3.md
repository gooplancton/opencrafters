In this stage, your engine starts trading.

### The strategy

The exchange's reference price is a good estimate of an instrument's fair value (`theo`). When someone is willing to trade far enough from it, you take the trade:

- **Buy** when someone offers below fair value: `ask_qty > 0` and `ask_price <= theo - edge`. Buy `ask_qty` at `ask_price`.
- Otherwise, **sell** when someone bids above it: `bid_qty > 0` and `bid_price >= theo + edge`. Sell `bid_qty` at `bid_price`.

`edge` comes from `--edge`. Keep the latest reference price per symbol, and don't trade a symbol until you've received its reference price. Check every quote in every packet: one packet can lead to several orders.

### New orders

Send each order to the exchange as a 40-byte message:

| Offset | Size | Field             |                                                  |
|--------|------|-------------------|--------------------------------------------------|
| 0      | 1    | type              | `'O'`                                            |
| 1      | 8    | `client_order_id` | u64: 1 for your first order, then 2, 3, …        |
| 9      | 2    | `symbol`          | u16                                              |
| 11     | 1    | `side`            | `'B'` (buy) or `'S'` (sell)                      |
| 12     | 8    | `price`           | i64                                              |
| 20     | 4    | `qty`             | u32                                              |
| 24     | 8    | `md_seq`          | u64: `seq` of the packet that triggered the order |
| 32     | 8    | `rx_time`         | u64: set it to `0` for now                       |

Orders are **immediate-or-cancel** (IOC): they trade against what's available right now, and whatever can't be filled is canceled. In this stage the exchange cancels every order. You'll handle its answers in the next stage, but read them from the socket anyway, or its buffers will fill up.

### Tests

The tester will send market data and check that you send exactly the expected orders, in order, and nothing else.
