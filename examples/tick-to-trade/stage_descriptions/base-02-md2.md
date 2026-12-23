In this stage, you'll receive and decode **market data**.

### UDP market data

Exchanges publish market data over UDP (usually multicast): it's fast and one packet reaches every subscriber, at the cost of no delivery guarantees. Here, the feed sends packets to `127.0.0.1:<md-port>`, so bind a UDP socket to that address.

Every packet starts with a 16-byte header, followed by one or more messages back to back. Little-endian throughout:

| Offset | Size | Field       |                                              |
|--------|------|-------------|----------------------------------------------|
| 0      | 8    | `seq`       | packet sequence number (u64)                 |
| 8      | 8    | `send_time` | when the exchange sent it, ns since the epoch (u64) |

**Reference price** (`R`, 11 bytes): the fair value of an instrument (something you can trade, such as a stock), published by the exchange.

| Offset | Size | Field    |      |
|--------|------|----------|------|
| 0      | 1    | type     | `'R'`|
| 1      | 2    | `symbol` | u16  |
| 3      | 8    | `price`  | i64, in ticks |

**Quote** (`Q`, 27 bytes): the best prices at which others are willing to trade an instrument. The **bid** is the highest price somebody will buy at, and the **ask** (or offer) is the lowest price somebody will sell at. `qty` is how much they want to trade.

| Offset | Size | Field       |      |
|--------|------|-------------|------|
| 0      | 1    | type        | `'Q'`|
| 1      | 2    | `symbol`    | u16  |
| 3      | 8    | `bid_price` | i64  |
| 11     | 4    | `bid_qty`   | u32  |
| 15     | 8    | `ask_price` | i64  |
| 23     | 4    | `ask_qty`   | u32  |

Prices are integers in **ticks** (the instrument's minimum price increment), so no floating point is needed.

### Tests

The tester will run your program with the `md` command:

```bash
$ ./your_program.sh md --md-port 36683
ready
seq=219419 R sym=794 px=2763
seq=219420 Q sym=915 bid=10@41071 ask=7@41075
```

Print `ready` once your socket is bound (the tester waits for it before sending), then one line per message:

- `seq=<seq> R sym=<symbol> px=<price>`
- `seq=<seq> Q sym=<symbol> bid=<bid_qty>@<bid_price> ask=<ask_qty>@<ask_price>`

### Notes

- In the `trade` command (stage 1), bind the market data socket **before** logging on: the tester starts sending data right after your logon.
