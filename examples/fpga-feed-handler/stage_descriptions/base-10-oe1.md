In this stage, you'll turn orders into bytes for the exchange.

### Order messages

An order message is 24 bytes, little-endian:

| Offset | Size | Field             |                                           |
|--------|------|-------------------|-------------------------------------------|
| 0      | 1    | type              | `'O'` (`0x4f`)                            |
| 1      | 8    | `client_order_id` | 1 for the first order after reset, then 2, 3, … |
| 9      | 2    | `symbol`          |                                           |
| 11     | 1    | `side`            | `'B'` or `'S'`                            |
| 12     | 8    | `price`           |                                           |
| 20     | 4    | `qty`             |                                           |

### Parallel to serial

On `order_valid`, load the whole message into one wide register with byte 0 in the lowest bits. Then output its low byte and shift it right by 8 bits every cycle: the reverse of the shift registers that assembled your fields.

### Ports

Write a module named `order_encoder`:

| Port | Direction | Width | Meaning |
|------|-----------|-------|---------|
| `clk`, `rst` | input | 1 | |
| `order_valid`, `order_side`, `order_symbol`, `order_price`, `order_qty` | input | | an order, as `signal_gen` outputs it |
| `out_valid`, `out_data`, `out_last` | output | | the message stream |

The first byte must come out within 2 cycles of `order_valid`, followed by the other 23 on **consecutive** cycles, with `out_last` on the last one. Orders arrive at least 24 cycles apart.

### Tests

The tester sends orders and checks every byte of every message.
