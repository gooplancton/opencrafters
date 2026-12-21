Welcome to the FPGA feed handler! Exchanges publish market data as UDP packets, and the fastest trading firms process them in hardware: an FPGA reads the packet straight from the network cable, decides to trade, and sends an order back in a few hundred nanoseconds. You'll build that pipeline, from raw Ethernet bytes to order messages.

This challenge builds on the basics of digital design (registers, state machines and simulation). If they're new to you, do "Build your own UART" first.

### Byte streams

A network interface on an FPGA (the MAC) hands you packets one byte per clock cycle, as a **stream**:

| Signal     | Meaning                                              |
|------------|------------------------------------------------------|
| `in_valid` | a byte is present in this cycle                      |
| `in_data`  | the byte (8 bits)                                    |
| `in_last`  | this byte is the last of its packet                  |

When `in_valid` is 0, the other signals mean nothing: ignore them. Packets can have **idle cycles** in the middle, so always check `in_valid`.

```
cycle     0    1    2    3    4    5    6    7
in_valid  ‾‾‾‾‾‾‾‾‾‾‾‾‾‾____‾‾‾‾‾‾‾‾‾‾‾‾‾‾____
in_data   45   00   1c   ..   11   37   ab   ..
in_last   ____________________‾‾‾‾_______________
          |---- packet 1 (5 bytes) ---| packet 2 ...
```

### The stream counter

| Port      | Direction | Width | Meaning                                       |
|-----------|-----------|-------|-----------------------------------------------|
| `clk`     | input     | 1     | clock                                         |
| `rst`     | input     | 1     | synchronous reset                             |
| `in_valid`, `in_data`, `in_last` | input | 1, 8, 1 | the byte stream               |
| `packets` | output    | 16    | number of complete packets received           |
| `bytes`   | output    | 32    | number of bytes received                      |

Both counts are registers: in each cycle they show the totals of the previous cycles.

### Tests

The tester sends packets with random idle cycles and checks both counters on every cycle.
