Registers hold 128 bytes. For anything larger, a CPU needs memory. In this stage, you'll read from it.

### The data port

Your CPU gets a second memory port, for data:

| Port         | Direction | Width | Meaning                                                 |
|--------------|-----------|-------|---------------------------------------------------------|
| `dmem_rdata` | input     | 32    | the memory word that contains `dmem_addr`, in the same cycle |
| `dmem_addr`  | output    | 32    | address to access (in bytes)                            |

{{#language_is_spade}}
Add `dmem_rdata` as the last parameter, and `dmem_addr` at the end of your output struct.
{{/language_is_spade}}

The memory always returns the whole **aligned word**: for `dmem_addr` = `0x1002` you get the four bytes at `0x1000` to `0x1003`. RISC-V is little-endian, so the byte at `0x1000` is in bits 7 to 0, and the byte at `0x1003` in bits 31 to 24.

### Loads

Loads have the opcode `0000011`. The address is `rs1 + imm`. In assembly, that's written as `imm(rs1)`: `lw x1, 8(x2)` loads the word at address `x2 + 8` into `x1`.

| `funct3` | Instruction | Loads                                 |
|----------|-------------|---------------------------------------|
| `000`    | `lb`        | a byte, sign-extended                 |
| `001`    | `lh`        | a halfword (2 bytes), sign-extended   |
| `010`    | `lw`        | a word (4 bytes)                      |
| `100`    | `lbu`       | a byte, extended with zeros           |
| `101`    | `lhu`       | a halfword, extended with zeros       |

For example, if the word at `0x1000` is `0x807f01ff`:

| Instruction          | Result       |
|----------------------|--------------|
| `lb` from `0x1000`   | `0xffffffff` |
| `lbu` from `0x1000`  | `0x000000ff` |
| `lb` from `0x1002`   | `0x0000007f` |
| `lh` from `0x1002`   | `0xffff807f` |

### Tests

The tester runs every load at every possible offset within a word, and then a random program that mixes loads with everything else.

### Notes

- Addresses are always **aligned** in this challenge: halfwords at even addresses, words at multiples of 4. Real CPUs raise an exception for the others, or handle them more slowly.
- A small shifter helps: move the byte you want down to bit 0 first, then extend it.
