In this stage, you'll write to memory.

### Byte lanes

The memory stores whole words, but `sb` must change a single byte. So the memory has a **write mask** with one bit per byte: bit 0 enables bits 7 to 0 of the word, bit 1 enables bits 15 to 8, and so on.

| Port         | Direction | Width | Meaning                                                    |
|--------------|-----------|-------|------------------------------------------------------------|
| `dmem_wdata` | output    | 32    | the word to write                                          |
| `dmem_wmask` | output    | 4     | which of its bytes to write; 0 when nothing is stored      |

{{#language_is_spade}}
Add both at the end of your output struct, after `dmem_addr`.
{{/language_is_spade}}

The memory is written on the rising clock edge, at the word that contains `dmem_addr`.

### Stores

Stores have the opcode `0100011`. The address is `rs1 + imm`, and the value comes from `rs2`. In assembly, the value comes first: `sw x6, 4(x5)` stores `x6` at address `x5 + 4`.

| `funct3` | Instruction | Stores                     |
|----------|-------------|----------------------------|
| `000`    | `sb`        | the low byte of `rs2`      |
| `001`    | `sh`        | the low halfword of `rs2`  |
| `010`    | `sw`        | all of `rs2`               |

The data has to be on the right **lane**. With `x6` = `0x11223344`:

| Instruction              | `dmem_wdata`  | `dmem_wmask` |
|--------------------------|---------------|--------------|
| `sw x6` to `0x1000`      | `0x11223344`  | `1111`       |
| `sh x6` to `0x1002`      | `0x3344....`  | `1100`       |
| `sb x6` to `0x1001`      | `0x....44..`  | `0010`       |

The dots are bytes the memory ignores, so they can be anything.

### Tests

The tester checks the address, data and mask of every store, and that nothing is written by other instructions. It runs every store on every lane, and then a random program that also loads the values back.

### Notes

- Stores don't write a register: `retire_rd` must be 0.
- Stores use the S-type immediate, not the I-type one that loads use.
