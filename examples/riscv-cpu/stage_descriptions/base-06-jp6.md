In this stage, you'll add **jumps**, the instructions behind function calls and returns.

### Jump and link

| Opcode    | Instruction          | Next `pc`                              | Writes to `rd` |
|-----------|----------------------|----------------------------------------|----------------|
| `1101111` | `jal rd, offset`     | `pc + imm`                             | `pc + 4`       |
| `1100111` | `jalr rd, imm(rs1)`  | `(rs1 + imm)`, with the lowest bit set to 0 | `pc + 4`  |

Jumps are always taken. `pc + 4`, the address of the following instruction, is called the **link**: it's where a function has to return to. By convention it's kept in `x1`, also known as `ra` (return address):

```
        jal  x1, double        # call: x1 = address of the next instruction
        ...
double: add  x10, x10, x10
        jalr x0, 0(x1)         # return: jump to x1, and throw away the link
```

A plain "goto" is `jal x0, label`.

### Tests

The tester runs a program with calls, returns and computed jumps, and then a random program with jumps and branches.

### Notes

- `jalr x1, 0(x1)` is valid. The target is computed from the **old** value of `x1`.
- As with branches, the tester prints the address a `jal` goes to, not its offset.
- `jalr` adds the immediate to `rs1`, not to `pc`.
- Clearing the lowest bit matters: the tester jumps to an odd address, and expects `retire_pc` to be even.
