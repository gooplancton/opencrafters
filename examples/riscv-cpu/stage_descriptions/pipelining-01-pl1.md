In your CPU, one clock cycle has to be long enough for an instruction to go through everything: memory, register file, ALU, memory again, register file. Most of the hardware is idle most of the time. In this stage, you'll build a second CPU that works like an assembly line.

### The classic five-stage pipeline

Split the work into five steps, with registers between them. Each instruction spends one cycle in each stage, and a new one enters every cycle:

| Stage              | Work                                                    |
|--------------------|---------------------------------------------------------|
| **IF**, fetch      | read the instruction at `pc`                            |
| **ID**, decode     | decode it and read the registers                        |
| **EX**, execute    | use the ALU                                             |
| **MEM**, memory    | load or store                                           |
| **WB**, write back | write the result to the register file, and retire       |

```
cycle             0    1    2    3    4    5    6
addi x1, x0, 1    IF   ID   EX   MEM  WB
addi x2, x0, 2         IF   ID   EX   MEM  WB
addi x3, x0, 3              IF   ID   EX   MEM  WB
```

An instruction still takes five cycles, but one **finishes** every cycle, and each cycle can be much shorter.

The registers between two stages hold everything the instruction needs later: its `pc`, its `rd`, and its **control signals**: what the decoder found out about it, such as the ALU operation and whether it writes a register. An instruction in WB must use its own `rd`, not the one of whatever is being decoded at that moment.

### The pipelined CPU

Name it `cpu_pipelined`, and keep your `cpu`: the earlier stages still test it. The ports are the same, without `halted`:

| Port           | Direction | Width |
|----------------|-----------|-------|
| `clk`, `rst`   | input     | 1     |
| `imem_rdata`   | input     | 32    |
| `dmem_rdata`   | input     | 32    |
| `imem_addr`    | output    | 32    |
| `retire_valid` | output    | 1     |
| `retire_pc`    | output    | 32    |
| `retire_rd`    | output    | 5     |
| `retire_wdata` | output    | 32    |
| `dmem_addr`    | output    | 32    |
| `dmem_wdata`   | output    | 32    |
| `dmem_wmask`   | output    | 4     |

The `retire_*` outputs now belong to the instruction in WB, and the `dmem_*` outputs to the one in MEM. Give each stage a **valid bit**, cleared by the reset: while the pipeline fills up, the later stages are empty and must not retire or store anything.

### Hazards come later

If an instruction needs a result that's still in the pipeline, it reads an old value from the register file. That's a **data hazard**, and you'll solve it in the next stage. In this stage, there are always at least 3 other instructions between one that writes a register and one that reads it. There are no branches or jumps either.

### Tests

The tester runs programs with ALU instructions, loads and stores, and checks:

- every retired instruction and every store, like before
- that the first instruction retires in the fifth cycle, four cycles after it's fetched
- that one instruction retires in every cycle after that (up to 2 cycles plus 2% of the instructions are tolerated)

### Notes

- Everything you've built can be reused: the ALU, the register file, the immediate generator and your decoder.
- Naming signals after their stage (`ex_pc`, `mem_rd`, `wb_value`) prevents most mistakes.
{{#language_is_spade}}
- Units can refer to signals that are defined further down if you announce them with `decl`, for example `decl wb_rd, wb_value;`.
- `reg(clk) valid: bool reset(rst: false) = ...;` has a reset. Most pipeline registers don't need one, as long as the valid bit does.
{{/language_is_spade}}
