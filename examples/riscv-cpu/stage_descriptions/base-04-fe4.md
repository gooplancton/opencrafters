In this stage, you'll connect your building blocks into a CPU that fetches and executes instructions.

### One instruction per cycle

Your CPU will be a **single-cycle** design: everything an instruction does happens within one clock cycle.

```
      +----+   imem_addr   +--------+ imem_rdata  +---------+ rs1  +-----+
  +-->| pc |-------------->| memory |------------>| decode, |----->| ALU |--+
  |   +----+               +--------+             | regfile |----->|     |  |
  |      |                                        +---------+ rs2  +-----+  |
  +-- +4 +                                             ^        or imm      |
                                                       +--------------------+
                                                              result
```

1. **Fetch**: a register, the **program counter** (`pc`), holds the address of the current instruction. The memory answers in the same cycle.
2. **Decode**: extract the register numbers, the immediate and the operation.
3. **Execute**: compute the result with the ALU.
4. **Write back**: store it in `rd`, on the clock edge that also moves `pc` to the next instruction, 4 bytes further.

### The CPU

Name it `cpu`:

| Port           | Direction | Width | Meaning                                                   |
|----------------|-----------|-------|-----------------------------------------------------------|
| `clk`, `rst`   | input     | 1     | clock and synchronous reset                               |
| `imem_rdata`   | input     | 32    | the instruction at `imem_addr`, in the same cycle         |
| `imem_addr`    | output    | 32    | address of the instruction to fetch (in bytes)            |
| `retire_valid` | output    | 1     | an instruction completes in this cycle                    |
| `retire_pc`    | output    | 32    | its address                                               |
| `retire_rd`    | output    | 5     | the register it writes, or 0 if it doesn't write one      |
| `retire_wdata` | output    | 32    | the value it writes                                       |

While `rst` is 1, set `pc` to 0. The program starts at address 0.

The `retire_*` outputs form a **trace port**: real CPUs have them too (look up the RISC-V Formal Interface), because comparing completed instructions with a reference model is the best way to find bugs. In a single-cycle CPU, an instruction retires every cycle, so `retire_valid` is simply 1 when `rst` is 0.

{{#language_is_spade}}
Return a struct with the output fields in the order of the table. Later stages add fields at the end.
{{/language_is_spade}}

### Instructions

Fields, from the top bit to the bottom: `funct7` = `instr[31:25]`, `rs2` = `instr[24:20]`, `rs1` = `instr[19:15]`, `funct3` = `instr[14:12]`, `rd` = `instr[11:7]`, `opcode` = `instr[6:0]`.

| Opcode    | Instructions                                               | Result                                  |
|-----------|------------------------------------------------------------|-----------------------------------------|
| `0110011` | OP: `add sub sll slt sltu xor srl sra or and`              | `rs1 op rs2`                            |
| `0010011` | OP-IMM: `addi slli slti sltiu xori srli srai ori andi`     | `rs1 op imm`                            |
| `0110111` | `lui` (load upper immediate)                               | `imm`                                   |
| `0010111` | `auipc` (add upper immediate to pc)                        | `pc + imm`                              |

Why `lui` and `auipc`? The immediate of `addi` only has 12 bits, too few for most addresses and large constants. `lui` sets the upper 20 bits, and an `addi` after it adds the lower 12. `auipc` does the same, but relative to the current instruction, so a program can find its data wherever it's loaded.

For OP, the ALU operation is `{instr[30], funct3}`: that's where stage 1's numbers come from.

### Tests

The tester runs several programs, and compares every retired instruction with a reference model. At the first difference, it shows the instruction, the correct results of the ones before it, and a waveform:

```
A first program: instruction #4, `sub x4, x1, x2` at pc 0x0000000c, should write 0xfffffffe to x4, got 0x0000000c

The program up to here, with the correct results:
    0x00000000  addi x1, x0, 5             x1 = 0x00000005
    0x00000004  addi x2, x0, 7             x2 = 0x00000007
    0x00000008  add x3, x1, x2             x3 = 0x0000000c
  > 0x0000000c  sub x4, x1, x2             x4 = 0xfffffffe
    where x1 = 0x00000005, x2 = 0x00000007
```

### Notes

- There is no `subi`. In `addi x1, x0, -1`, `instr[30]` is part of the immediate, so it must not turn the addition into a subtraction. For OP-IMM, bit 30 only counts for shifts (`srai`).
- Instructions that write to `x0` have `retire_rd` = 0, and `retire_wdata` is then ignored.
- `imem_addr` counts bytes, and instructions are 4 bytes long.
