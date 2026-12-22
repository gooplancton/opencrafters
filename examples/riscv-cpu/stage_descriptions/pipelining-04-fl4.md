In this stage, your pipeline will run branches and jumps, and with them, real programs.

### Control hazards

A branch is decided in EX. By then, the two instructions after it are already in the pipeline:

```
cycle              0    1    2    3    4    5    6
beq x1, x1, there  IF   ID   EX   MEM  WB
addi x2, x0, 1          IF   ID   --                    <- wrong!
addi x3, x0, 1               IF   --                    <- wrong!
there: ...                        IF   ID   EX   MEM ...
```

If the branch isn't taken, that's great: no time is lost. Your CPU **predicts** that every branch isn't taken, simply by continuing to fetch. If it's taken, the two instructions in IF and ID must disappear without a trace: that's a **flush**.

### Flushing

When the instruction in EX is a taken branch, a `jal` or a `jalr`:

- set `pc` to the target
- clear the valid bit of the instructions that would enter ID and EX

An instruction without its valid bit must not write a register, store anything, retire, **or change the pc**.

### Tests

The tester runs a program that checks that skipped instructions have no effect, calls and returns, a random program, and the five C programs from "Programs written in C". (They end with an endless loop instead of an `ecall` here.)

Each taken branch or jump may cost 2 cycles, and each load-use stall 1 cycle. Up to 2 cycles plus 2% of the instructions are tolerated beyond that.

### Notes

- What if a stall and a flush happen in the same cycle? Think about which instruction is being stalled, and whether it should run at all.
- Branches and `jalr` read registers, so their operands need forwarding too, and they can cause load-use stalls.
- The link of `jal` and `jalr` is a result like any other, and must be forwarded.
