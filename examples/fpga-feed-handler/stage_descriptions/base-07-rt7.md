In this stage, you'll store a reference price for every symbol in **block RAM**.

### Block RAM

FPGAs have dedicated memory blocks (block RAM, or BRAM): far denser than registers, but with a catch. Reads are **synchronous**: you present an address in one cycle, and the data comes out in the next. Synthesis tools recognize a memory written and read inside a clocked block as BRAM:

{{#language_is_systemverilog}}
```systemverilog
logic [63:0] prices [256];
always_ff @(posedge clk) begin
    rd_price <= prices[rd_symbol];                  // read: available next cycle
    if (wr_en) prices[wr_symbol] <= wr_price;       // write
end
```

Because both use non-blocking assignments, a read and a write of the same address in the same cycle return the **old** value: that's called read-first.
{{/language_is_systemverilog}}
{{#language_is_spade}}
```spade
let prices: Memory<uint<64>, 256> = inst std::mem::clocked_memory(clk, [(wr_en, wr_symbol, wr_price)]);
reg(clk) rd_price = inst std::mem::read_memory(prices, rd_symbol); // available next cycle
```

The register after `read_memory` is what makes it a block RAM read. A read and a write of the same address in the same cycle return the **old** value: that's called read-first.
{{/language_is_spade}}

BRAM contents can't be reset, but you need to know which symbols have a price yet. Track that separately in a 256-bit register that the reset clears.

{{#language_is_spade}}
To work with a single bit of a wide register, use shifts: `x >> n` moves bit `n` to the lowest position, and a 1 shifted left by `n` has only bit `n` set. Both operands need the same width, so `zext` the symbol first.
{{/language_is_spade}}

### Ports

Write a module named `ref_table`:

| Port        | Direction | Width | Meaning                                                   |
|-------------|-----------|-------|-----------------------------------------------------------|
| `clk`, `rst`| input     | 1     |                                                           |
| `wr_en`     | input     | 1     | store `wr_price` for `wr_symbol`                          |
| `wr_symbol` | input     | 8     | 256 symbols                                               |
| `wr_price`  | input     | 64    |                                                           |
| `rd_symbol` | input     | 8     | symbol to read                                            |
| `rd_price`  | output    | 64    | its price, one cycle after `rd_symbol` (read-first)       |
| `rd_known`  | output    | 1     | whether it had a price, one cycle after `rd_symbol`       |

### Tests

The tester writes and reads random symbols, including reads and writes of the same symbol in the same cycle.
