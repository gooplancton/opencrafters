In this stage, you'll handle the one data hazard that forwarding can't solve.

### Too late

```
cycle             0    1    2    3    4    5
lw  x1, 0(x2)     IF   ID   EX   MEM  WB
add x3, x1, x4         IF   ID   EX
```

The memory delivers `x1` at the end of cycle 3, but `add` needs it at the beginning of that cycle. Hardware can't send values back in time, so `add` has to wait for one cycle:

```
cycle             0    1    2    3    4    5    6    7
lw  x1, 0(x2)     IF   ID   EX   MEM  WB
add x3, x1, x4         IF   ID   ID   EX   MEM  WB
sub x5, x6, x7              IF   IF   ID   EX   MEM  WB
```

After that, forwarding from WB delivers the value as usual.

### Stalling

When the instruction in EX is a load, and the one in ID reads the register it writes:

- keep `pc` and the IF/ID registers as they are, so that both instructions try again
- send a **bubble** into EX: an empty slot, with its valid bit at 0

### Tests

The tester runs programs with loads whose value is used immediately: as an operand, as an address, and as the data of a store. It allows exactly one lost cycle for each instruction that uses the value loaded by the instruction right before it, and none anywhere else. (2 extra cycles are tolerated per program.)

If your CPU is too slow, the tester shows the first instruction that was delayed for no good reason.

### Notes

- Only stall when the register is **really** read. `lui` and `jal` have no source registers: the bits where others have `rs1` and `rs2` belong to the immediate. The same goes for `rs2` in `addi`.
- Loads into `x0` never cause a stall.
