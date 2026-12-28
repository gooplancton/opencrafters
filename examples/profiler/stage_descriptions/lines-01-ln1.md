In this stage, you'll find the line of source code that an instruction comes from.

### The line table

With `-g`, the compiler adds debug information in a format called **DWARF**. The section `.debug_line` has a table that maps addresses to files and lines:

| Address  | File     | Line |
|----------|----------|------|
| `0x1139` | `work.c` | 12   |
| `0x1140` | `work.c` | 13   |
| `0x114a` | `util.h` | 5    |
| `0x1151` | `work.c` | 14   |

A row is valid from its address up to the next row. Like the unwind information, the table is stored as a program that builds it.

### The header

The section has one **unit** for each source file that was compiled. Read them one after the other. All programs in this challenge use DWARF version 5:

| Size   | Field                                                                          |
|--------|--------------------------------------------------------------------------------|
| 4      | length of the unit, not including these 4 bytes                                |
| 2      | version, 5                                                                     |
| 1 + 1  | sizes of addresses and segments, skip them                                     |
| 4      | length of the rest of the header. The program starts after it.                 |
| 1      | *minimum instruction length*                                                   |
| 1 + 1  | skip them                                                                      |
| 1      | *line base*, signed                                                            |
| 1      | *line range*                                                                   |
| 1      | *opcode base*                                                                  |
| opcode base - 1 | number of operands of each standard opcode, starting with opcode 1    |
|        | table of directories                                                           |
|        | table of files                                                                 |

Both tables have the same format:

1. The number of columns (1 byte), and for each column two ULEB128 numbers: its content (`1` is the path) and its form.
2. The number of entries (ULEB128), and then the entries with all their columns.

| Form   | Format                                                                             |
|--------|------------------------------------------------------------------------------------|
| `0x1f` | 4 bytes: position of a text in the section `.debug_line_str`                       |
| `0x0e` | 4 bytes: position of a text in the section `.debug_str`                            |
| `0x08` | the text itself, ends with a zero byte                                             |
| `0x0b`, `0x05`, `0x06` | a number with 1, 2 or 4 bytes                                      |
| `0x0f` | ULEB128                                                                            |
| `0x1e` | 16 bytes, a checksum                                                               |

### The program

The machine has three registers that matter: `address` = 0, `file` = 1 and `line` = 1. Read one byte at a time:

**At least the opcode base**: a *special opcode*. It does everything at once, and most of the program consists of them. With `n = opcode - opcode base`:

- `address += (n / line range) * minimum instruction length`
- `line += line base + n % line range`
- add a row

**Less than the opcode base**: a *standard opcode*.

| Opcode | Operands  | Meaning                                                                      |
|--------|-----------|------------------------------------------------------------------------------|
| 1      |           | add a row                                                                    |
| 2      | ULEB128   | `address +=` operand × minimum instruction length                            |
| 3      | SLEB128   | `line +=` operand                                                            |
| 4      | ULEB128   | `file =` operand                                                             |
| 8      |           | advance the address like special opcode 255, but don't change the line or add a row |
| 9      | 2 bytes   | `address +=` operand                                                         |
| others |           | no effect. The header has the number of their operands, all ULEB128.         |

**0**: an *extended opcode*. A ULEB128 number gives the size of the rest, and the next byte the kind:

- `1`: the end of a **sequence**. The current address is the end of the last row. Then all registers get their initial values back.
- `2`: `address =` the next 8 bytes.
- Skip all others with the help of the size.

Files are numbered from 0. Addresses only grow within a sequence, but sequences can have any order.

### The command

`lines` reads addresses from stdin, and prints the name of the file, without directories, and the line:

```bash
$ printf '0x1140\n0x10\n' | ./your_program.sh lines ./program
work.c:13
??:0
```

If several rows have the same address, the last one counts. Addresses outside of all sequences are `??:0`.

### Tests

The tester will ask for thousands of addresses in a program with two source files and a header file, compiled with `-O2` and with `-O0`.

### Notes

- Sort the sequences by their start, and use a binary search twice: for the sequence, and for the row in it.
- `readelf --debug-dump=decodedline` prints the table.
- An address can be in a header file: the compiler copies small functions into their callers (**inlining**).
