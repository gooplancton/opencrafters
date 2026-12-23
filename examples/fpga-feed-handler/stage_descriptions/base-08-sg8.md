In this stage, your hardware starts trading.

### The strategy

The exchange's reference price is a good estimate of what a symbol is really worth, its **theoretical value**, or `theo` for short. If someone sells for clearly less, you buy from them. If someone pays clearly more, you sell to them. `min_edge` says how large the difference must be to be worth a trade.

(It's the same strategy as in "Build your own tick-to-trade engine", but you don't need to know that course.)

Keep the latest reference price of every symbol. When a quote arrives:

- **Buy** if `ask_qty > 0` and `ask_price <= theo - min_edge`: buy `ask_qty` at `ask_price`.
- Otherwise **sell** if `bid_qty > 0` and `bid_price >= theo + min_edge`: sell `bid_qty` at `bid_price`.
- Never trade a symbol without a reference price.

(`edge` is a reserved word in SystemVerilog, hence `min_edge`.) Prices in the tests are positive, and symbols are below 256: use the low 8 bits as the table index.

### Pipelining

The reference price comes from your `ref_table`, one cycle after you ask. So split the work into **pipeline stages**, separated by registers:

```
cycle 0   message arrives: read theo[symbol], register the quote
cycle 1   compare the quote with theo, register the order
cycle 2   order_valid = 1
```

Each stage does a little work per cycle, and a new message can enter while the previous one is still in flight. That's how hardware stays fast. Reference price messages write to the table in cycle 0.

### Ports

Write a module named `signal_gen`:

| Port | Direction | Width | Meaning |
|------|-----------|-------|---------|
| `clk`, `rst` | input | 1 | |
| `msg_valid`, `msg_type`, `symbol`, `price_a`, `qty_a`, `price_b`, `qty_b` | input | | messages, as your `msg_parser` outputs them |
| `min_edge` | input | 16 | |
| `order_valid` | output | 1 | 1 for one cycle per order |
| `order_side` | output | 8 | `'B'` (`0x42`) or `'S'` (`0x53`) |
| `order_symbol` | output | 16 | |
| `order_price` | output | 64 | |
| `order_qty` | output | 32 | |

Each order must come within 4 cycles of its quote's `msg_valid`, in order.

{{#language_is_spade}}
Comparisons need operands of the same width, and `a + b` is one bit wider than its operands: `zext` the other side to match.
{{/language_is_spade}}

### Tests

The tester sends reference prices and quotes, resets your design halfway (which must forget every price), and checks each order and its latency.
