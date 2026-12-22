Many instructions contain a constant, called an **immediate**: the 5 in `addi x1, x0, 5`, or the distance of a jump. In this stage, you'll extract it.

### Instruction formats

Every RV32I instruction is 32 bits. The low 7 bits are the **opcode**, which determines the format of the rest. The register numbers are always in the same place, but the immediate uses whatever bits are left:

| Format | Opcodes                                                      | Immediate                                                              |
|--------|--------------------------------------------------------------|------------------------------------------------------------------------|
| I      | `0010011` (OP-IMM), `0000011` (loads), `1100111` (JALR)      | `imm[11:0]` = `instr[31:20]`                                           |
| S      | `0100011` (stores)                                           | `imm[11:5]` = `instr[31:25]`, `imm[4:0]` = `instr[11:7]`               |
| B      | `1100011` (branches)                                         | `imm[12]` = `instr[31]`, `imm[11]` = `instr[7]`, `imm[10:5]` = `instr[30:25]`, `imm[4:1]` = `instr[11:8]`, `imm[0]` = 0 |
| U      | `0110111` (LUI), `0010111` (AUIPC)                           | `imm[31:12]` = `instr[31:12]`, `imm[11:0]` = 0                         |
| J      | `1101111` (JAL)                                              | `imm[20]` = `instr[31]`, `imm[19:12]` = `instr[19:12]`, `imm[11]` = `instr[20]`, `imm[10:1]` = `instr[30:21]`, `imm[0]` = 0 |

Here, `imm[11:5]` means bits 11 to 5 of the immediate, and `instr[31:25]` bits 31 to 25 of the instruction. As an example, this is `addi x1, x0, 5`, which is the number `0x00500093`:

```
imm[11:0]      rs1    funct3  rd     opcode
000000000101   00000  000     00001  0010011
5              x0             x1     OP-IMM
```

In the B and J formats, the immediate is the distance of a jump in bytes. Instructions never start at an odd address, so bit 0 is always 0 and isn't stored.

The table looks chaotic, but there's a reason: each immediate bit comes from as few different places as possible, which keeps the hardware small. And `instr[31]` is always the sign bit.

Immediates are **sign-extended** to 32 bits: the top bit is copied into all the higher ones. For example, the 12-bit immediate `0xfff` becomes `0xffffffff`, which is -1.

### The immediate generator

| Port    | Direction | Width | Meaning                          |
|---------|-----------|-------|----------------------------------|
| `instr` | input     | 32    | an instruction                   |
| `imm`   | output    | 32    | its sign-extended immediate      |

Name it `imm_gen`. It's combinational. For other opcodes, `imm` can be anything.

{{#language_is_systemverilog}}
Concatenation and replication do all the work. This is a sign-extended I-type immediate:

```systemverilog
assign imm = { {20{instr[31]} }, instr[31:20] };
```
{{/language_is_systemverilog}}
{{#language_is_spade}}
Generic functions help here. This one extracts N bits, where N is inferred or given as `bits::<7>(instr, 0)`:

```spade
fn bits<#uint N>(instr: uint<32>, low: uint<32>) -> uint<N> {
    trunc(instr >> low)
}
```

`a.concat(b)` puts `a` above `b`, and `sext` extends an `int` with copies of its sign bit (while `zext` extends with zeros).
{{/language_is_spade}}

### Tests

For each format, the tester first sets one bit of the instruction at a time, so you can see exactly which bit ends up in the wrong place, and then tries random instructions.
