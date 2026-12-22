In this stage, you'll solve data hazards without losing a single cycle.

### The problem

```
cycle             0    1    2    3    4    5
add x1, x2, x3    IF   ID   EX   MEM  WB
sub x4, x1, x5         IF   ID   EX   MEM  WB
```

`sub` reads `x1` in cycle 2, but `add` only writes it at the end of cycle 4. A simple CPU would wait. But look closely: the ALU finishes computing `x1` in cycle 2, and `sub` only needs it in its EX stage, in cycle 3. The value exists, it's just not in the register file yet.

### Forwarding

**Forwarding** (or bypassing) takes the value directly from the pipeline register it's in. So for each operand of the instruction in EX, there are now three possible sources:

- the result of the instruction in **MEM**
- the value that the instruction in **WB** is about to write
- the value that was read from the register file in ID

A small circuit compares the operand's register number with the `rd` of the instructions in MEM and WB, and picks the right source. Sometimes more than one source matches. To see which one must win, draw the diagram for `addi x1, x1, 1` three times in a row.

### The third case

An instruction that's **three** places behind reads its registers in ID in the same cycle in which the value is written in WB. Your register file returns the old value in that cycle, so this needs a bypass too, between WB and ID.

### Tests

The tester runs programs in which instructions depend on the previous ones at every distance, including store data. Every instruction must still retire one cycle after the previous one.

A loaded value is never used by the very next instruction in this stage (that's the next one), but it can be used by the one after that.

### Notes

- Never forward `x0`: `addi x0, x1, 5` computes a value, but `x0` stays 0.
- Only forward from instructions that write a register, and that are valid. In a store or a branch, the bits of `rd` are part of the immediate.
- The value a store writes needs forwarding as well, not only the ALU's operands.
