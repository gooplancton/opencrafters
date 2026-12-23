So far, your CPU runs straight ahead. In this stage, you'll add **branches**: instructions that change where the program continues.

### Conditional branches

Branches have the opcode `1100011`. They compare `rs1` and `rs2`, and if the condition holds, the next instruction is at `pc + imm` instead of `pc + 4`. The branch is then said to be **taken**.

| `funct3` | Instruction | Taken when               |
|----------|-------------|--------------------------|
| `000`    | `beq`       | `rs1 == rs2`             |
| `001`    | `bne`       | `rs1 != rs2`             |
| `100`    | `blt`       | `rs1 < rs2`, signed      |
| `101`    | `bge`       | `rs1 >= rs2`, signed     |
| `110`    | `bltu`      | `rs1 < rs2`, unsigned    |
| `111`    | `bgeu`      | `rs1 >= rs2`, unsigned   |

`imm` is relative to the address of the branch itself, and it's often negative: that's how a loop jumps back to its start.

Branches don't write a register: `retire_rd` must be 0. The bits where other instructions have `rd` contain a part of the immediate here, so make sure you don't write to that register either.

### Tests

The tester runs each branch with several operand pairs, a program that computes a greatest common divisor, and a random program with loops. A wrong branch shows up in the **next** instruction:

```
instruction #8 should be at pc 0x00000020, after `blt x1, x2, 0x20` at pc 0x00000018 (taken), but `retire_pc` is 0x0000001c
```

The tester prints the address a branch goes to (here `0x20`), not its immediate. The `imm` in this instruction is the distance from `0x18` to `0x20`, which is 8.

### Notes

- The ALU can do either the comparison or the addition, but you need both in the same cycle. So one of them needs a circuit of its own.
- Look at the bits of `funct3` in the table: you need fewer than six comparisons.
