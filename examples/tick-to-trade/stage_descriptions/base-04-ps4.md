In this stage, you'll process **execution reports**, track your **position**, and enforce a **risk limit**.

### Execution reports

For every order, the exchange answers with a **fill** for the part that traded (if any), then a **cancel** for the rest:

**Fill** (`F`, 21 bytes): type `'F'`, `client_order_id` u64, `qty` u32, `price` i64

**Cancel** (`C`, 13 bytes): type `'C'`, `client_order_id` u64, `qty` u32

Your **position** in a symbol is the sum of your fills: buys add, sells subtract.

### Messages in a TCP stream

UDP delivers whole packets, but TCP is a stream of bytes that knows nothing about messages. One read can return several of them, for example a fill together with its cancel, or end in the middle of one. So process **every** complete message you've received, and keep the remaining bytes until the rest arrives. The type byte tells you how long each message is.

The very first byte in this stream is the `'A'` that answers your logon.

### Position limits

`--max-position` caps your exposure per symbol, in both directions. Count your open orders too, because they might fill:

- before buying: `room = max_position - position - open_buy_qty`
- before selling: `room = max_position + position - open_sell_qty`

where `open_*_qty` is the quantity of your orders on that side that hasn't been filled or canceled yet. Send `min(quoted qty, room)`, or nothing if `room <= 0`.

### Tests

The exchange now fills orders partially. The tester waits at least 15ms after each order before sending more market data, so your position is up to date if you **process execution reports as soon as they arrive**.

### Notes

- Don't block on one socket while the other has data. A loop that waits on the market data socket only reads execution reports when the next packet arrives, so it trades on a stale position. Use `poll(2)`, two threads, or non-blocking sockets.
