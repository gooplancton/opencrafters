In this stage, you'll find out where a function's caller is, for each of its instructions.

### The canonical frame address

The unwind information describes everything relative to one address, the **CFA** (canonical frame address). It's the value that the stack pointer had before the call. Here's a function on x86-64:

| Address  | Instruction      | CFA        | rbp       | Return address |
|----------|------------------|------------|-----------|----------------|
| `0x1139` | `push %rbp`      | `rsp + 8`  | unchanged | at CFA - 8     |
| `0x113a` | `sub $0x20,%rsp` | `rsp + 16` | at CFA - 16 | at CFA - 8   |
| `0x113e` | ...              | `rsp + 48` | at CFA - 16 | at CFA - 8   |

When you know the CFA, you know the rest: the return address, the saved registers, and the caller's stack pointer, which is the CFA itself.

### Instructions

Such a table would be larger than the code. So it's stored as instructions that build it. Start with an empty row at the function's start address. Run the instructions of the CIE, and remember the result as the **initial rules**. Then run those of the FDE. `advance` instructions move to the next address. When the address is larger than the one you're looking for, stop: the current row is the answer.

For the first three, the upper 2 bits are the instruction, and the lower 6 bits are an operand:

| Byte          | Operands            | Meaning                                                      |
|---------------|---------------------|--------------------------------------------------------------|
| `0x40 + n`    |                     | advance by *n* × code alignment                              |
| `0x80 + r`    | ULEB *o*            | register *r* is saved at CFA + *o* × data alignment          |
| `0xc0 + r`    |                     | register *r* gets its initial rule back                      |
| `0x00`        |                     | nothing                                                      |
| `0x02`, `0x03`, `0x04` | 1, 2 or 4 bytes *n* | advance by *n* × code alignment                     |
| `0x05`        | ULEB *r*, ULEB *o*  | like `0x80`                                                  |
| `0x06`        | ULEB *r*            | like `0xc0`                                                  |
| `0x07`        | ULEB *r*            | *r* is undefined: its value is lost                          |
| `0x08`        | ULEB *r*            | *r* is unchanged                                             |
| `0x09`        | ULEB *r*, ULEB *q*  | *r* is saved in register *q*                                 |
| `0x0a`        |                     | push the row (CFA and rules) on a stack                      |
| `0x0b`        |                     | pop it                                                       |
| `0x0c`        | ULEB *r*, ULEB *o*  | CFA = *r* + *o*                                              |
| `0x0d`        | ULEB *r*            | CFA uses register *r*, with the same offset                  |
| `0x0e`        | ULEB *o*            | CFA uses offset *o*, with the same register                  |
| `0x0f`        | ULEB size, data     | the CFA is an expression                                     |
| `0x10`, `0x16`| ULEB *r*, ULEB size, data | the rule for *r* is an expression                      |
| `0x11`        | ULEB *r*, SLEB *o*  | like `0x80`                                                  |
| `0x12`        | ULEB *r*, SLEB *o*  | CFA = *r* + *o* × data alignment                             |
| `0x13`        | SLEB *o*            | CFA uses offset *o* × data alignment                         |
| `0x2d`        |                     | arm64 only: return addresses are signed. Ignore it.          |
| `0x2e`        | ULEB                | ignore it                                                    |

Registers have numbers. You need three of them:

|                | x86-64      | arm64       |
|----------------|-------------|-------------|
| Stack pointer  | 7 (`rsp`)   | 31 (`sp`)   |
| Frame pointer  | 6 (`rbp`)   | 29 (`x29`)  |
| Return address | the number in the CIE (16) | the number in the CIE (30) |

### The command

`cfi` reads addresses from stdin, and prints the row for each:

```bash
$ printf '0x1139\n0x1140\n0x10\n' | ./your_program.sh cfi ./program
cfa=rsp+8 rbp=same ra=cfa-8
cfa=rsp+48 rbp=cfa-16 ra=cfa-8
none
```

- On arm64, the names are `sp` and `x29`. If the CFA uses any other register, print `r` and its number, such as `r10+0`.
- Rules for registers are `cfa-16` (saved there), `same` (no rule, or unchanged), `undefined`, `register` or `expr`.
- For an expression, print `cfa=expr`. You don't have to compute it.

### Tests

The tester will ask for rows in a program, a library with frame pointers, and your system's C library.

### Notes

- You only need the rules for the frame pointer and the return address. But you must read the operands of all instructions, or you lose your position.
- `readelf -wF` prints complete tables.
