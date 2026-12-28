In this stage, you'll find the information that programs have about their own stack frames.

### The problem

A frame pointer costs a register and a few instructions per function. For many years, compilers left it out by default. For these programs, and the C libraries of many distributions, your profiler loses the stack at the first function.

But the information exists. When a C++ program throws an exception, some code has to find the callers, and debuggers need it as well. The compiler writes it to a section called `.eh_frame`, and does so for C and Rust too. `strip` doesn't remove it.

### Entries

`.eh_frame` is a sequence of entries. Each one starts with its length (4 bytes, not including these 4). A length of 0 ends the section. Then there are 4 more bytes, which tell the kind of entry:

- **0**: a **CIE** (common information entry), with what many functions share.
- **Anything else**: an **FDE** (frame description entry), for one function. The number is the distance to its CIE, back from the position of this number itself.

A CIE continues with:

| Field                    | Format                                                        |
|--------------------------|---------------------------------------------------------------|
| Version                  | 1 byte                                                        |
| Augmentation             | text, ends with a zero byte                                   |
| Code alignment           | ULEB128                                                       |
| Data alignment           | SLEB128                                                       |
| Return address register  | ULEB128                                                       |
| Augmentation data        | if the text starts with `z`: size (ULEB128), then the data    |
| Instructions             | up to the end of the entry                                    |

The letters after `z` tell what's in the augmentation data, in this order. `R`: 1 byte, the **encoding** of the addresses in the FDEs. `L`: 1 byte, skip it. `P`: 1 byte with an encoding, and then an address in this encoding, skip both. `S` and `B` have no data.

An FDE continues with:

| Field                    | Format                                                        |
|--------------------------|---------------------------------------------------------------|
| Start of the function    | an address, in the CIE's encoding                             |
| Size of the function     | in the same format, but always a plain number                 |
| Augmentation data        | size (ULEB128), then the data. Skip it.                       |
| Instructions             | up to the end of the entry                                    |

### LEB128

LEB128 stores small numbers in few bytes. Each byte has 7 bits of the number, the lowest ones first, and the highest bit says whether there are more bytes. `e5 8e 26` is `0x65 + (0x0e << 7) + (0x26 << 14)` = 624485. In the signed version (SLEB128), bit 6 of the last byte is the sign: if it's set, all higher bits are 1. `7e` is -2.

### Encoded addresses

The lower 4 bits of the encoding are the format:

| Value  | Format           | Value  | Format           |
|--------|------------------|--------|------------------|
| `0x00` | 8 bytes          | `0x09` | SLEB128          |
| `0x01` | ULEB128          | `0x0a` | 2 bytes, signed  |
| `0x02` | 2 bytes          | `0x0b` | 4 bytes, signed  |
| `0x03` | 4 bytes          | `0x0c` | 8 bytes, signed  |
| `0x04` | 8 bytes          |        |                  |

If the next 3 bits (`encoding & 0x70`) are `0x10`, the number is relative to its own address: add the address of the section (`sh_addr`), plus the position of the number in the section. Almost all files use `0x1b`: 4 bytes, signed and relative.

### The command

`fde` reads addresses from stdin, like `resolve`. For each, it prints the start and the end of the FDE that covers it, or `none`:

```bash
$ printf '0x1140\n0x10\n' | ./your_program.sh fde ./program
0x1139-0x1166
none
```

### Tests

The tester will ask for thousands of addresses in a program, a library, and your system's C library, which has several thousand FDEs.

### Notes

- Read all FDEs once, sort them, and use a binary search.
- `readelf -wf` shows the content of the section.
- There's also `.eh_frame_hdr`, with a table that is already sorted. You can use it, but you don't have to.
