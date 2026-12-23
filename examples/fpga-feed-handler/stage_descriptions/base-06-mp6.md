In this stage, you'll decode the market data messages themselves, while their bytes are still arriving.

### Quotes and prices

Every product that's traded on the exchange, for example a stock, has a number: its **symbol**. The feed has two kinds of messages about it:

- A **quote** says what others offer right now. The **bid** is the highest price that someone is willing to pay, and the **ask** is the lowest price that someone wants to sell for. Each comes with a quantity (`qty`): how many units they want to trade.
- A **reference price** is the exchange's own estimate of what the product is worth.

### Messages

After the 16-byte header, a packet holds one or more messages back to back. The first byte of each message is its type, which tells you its length. All little-endian:

**Reference price** (`'R'` = `0x52`, 11 bytes)

| Offset | Size | Field    |
|--------|------|----------|
| 0      | 1    | type     |
| 1      | 2    | `symbol` |
| 3      | 8    | `price`  |

**Quote** (`'Q'` = `0x51`, 27 bytes)

| Offset | Size | Field       |
|--------|------|-------------|
| 0      | 1    | type        |
| 1      | 2    | `symbol`    |
| 3      | 8    | `bid_price` |
| 11     | 4    | `bid_qty`   |
| 15     | 8    | `ask_price` |
| 23     | 4    | `ask_qty`   |

### Ports

Write a module named `msg_parser`. The input is a payload stream. The outputs describe one message at a time:

| Port        | Width | Meaning                                                      |
|-------------|-------|--------------------------------------------------------------|
| `msg_valid` | 1     | 1 for one cycle, the cycle after a message's last byte       |
| `msg_type`  | 8     | `0x52` or `0x51`                                             |
| `symbol`    | 16    |                                                              |
| `price_a`   | 64    | `price` for `'R'`, `bid_price` for `'Q'`                     |
| `qty_a`     | 32    | `bid_qty` (quotes only)                                      |
| `price_b`   | 64    | `ask_price` (quotes only)                                    |
| `qty_b`     | 32    | `ask_qty` (quotes only)                                      |

This is the heart of a feed handler. Keep two counters: the byte's position in the packet (messages start at 16) and its position in the current message. At position 0 you learn the message's length; each field is a little-endian shift register enabled for its range of positions. At the message's last byte, start over at position 0 for the next message.

### Tests

The tester sends packets with 1 to 4 messages each and checks every `msg_valid` pulse and its fields.

### Notes

- Some FPGA feed handlers process 8 bytes per cycle to keep up with 10 Gb/s Ethernet. One byte per cycle keeps the logic simple, and the ideas are the same.
