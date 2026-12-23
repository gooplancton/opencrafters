A CPU that nobody can see isn't much fun. In this stage, you'll give it a serial port, and it will say hello.

### Memory-mapped devices

How does a program talk to a device? With ordinary loads and stores, to addresses that don't belong to the memory. Your system on a chip (SoC) uses this memory map:

| Address      | Access | Meaning                                                            |
|--------------|--------|--------------------------------------------------------------------|
| `0x00000000` | read, write | memory (64 KiB)                                               |
| `0x10000000` | write  | send the low byte through the UART                                 |
| `0x10000004` | read   | bit 0 is 1 if the UART is ready for a byte, the other bits are 0   |

Before each byte, the program waits until the UART is ready:

```
wait: lw   x8, 4(x5)       # x5 = 0x10000000
      andi x8, x8, 1
      beq  x8, x0, wait
      sb   x7, 0(x5)
```

### The UART transmitter

If you've built a UART before, reuse your transmitter. If not, it's a small state machine, and the "UART transmitter" stage of "Build your own UART" explains it in more detail. The line `tx` is 1 when idle, and each byte is sent as 10 bits: a **start bit** (0), the 8 data bits with the **lowest bit first**, and a **stop bit** (1). Each bit lasts `divisor` clock cycles.

A transmitter that's convenient here takes a byte when `valid` and `ready` are both 1, and keeps `ready` at 0 until it has sent the stop bit.

### The system

Name it `soc`. It contains your `cpu`, the transmitter, and the logic that decides who a load or store is for:

```
              +------------------- soc ------------------+
              |  +-----+                                 |
  memory <----+--| cpu |--- address decoder --- uart_tx -+--> tx
              |  +-----+                                 |
              +------------------------------------------+
```

| Port         | Direction | Width | Meaning                              |
|--------------|-----------|-------|--------------------------------------|
| `clk`, `rst` | input     | 1     | clock and reset                      |
| `divisor`    | input     | 16    | clock cycles per bit (at least 4)    |
| `imem_rdata` | input     | 32    | as for `cpu`                         |
| `dmem_rdata` | input     | 32    | as for `cpu`                         |
| `imem_addr`  | output    | 32    | as for `cpu`                         |
| `tx`         | output    | 1     | the serial line                      |
| `dmem_addr`  | output    | 32    | as for `cpu`                         |
| `dmem_wdata` | output    | 32    | as for `cpu`                         |
| `dmem_wmask` | output    | 4     | as for `cpu`, but 0 when the store is for the UART |

### Tests

The tester runs a program that prints a message, decodes `tx` like a serial terminal would, and compares the text. Afterwards, the program writes a checksum to memory and reads it back, to check that ordinary loads and stores still work.

### Notes

- A store to the UART must not reach the memory: set `dmem_wmask` to 0.
- A load from `0x10000004` must return the UART's status instead of `dmem_rdata`.
- `sb` to `0x10000000` puts the byte in the lowest lane, so it's in `dmem_wdata[7:0]`.
- Congratulations: this is a complete computer. With an FPGA board and a USB cable, it would really say hello.
