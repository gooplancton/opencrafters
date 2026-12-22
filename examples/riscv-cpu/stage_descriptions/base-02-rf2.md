In this stage, you'll build the **register file**: the 32 registers that instructions read their operands from and write their results to.

### Registers in RISC-V

There are 32 registers of 32 bits, `x0` to `x31`. Most instructions read two of them (`rs1` and `rs2`, for "source") and write one (`rd`, for "destination"), so the register file needs two **read ports** and one **write port**: a port is a set of wires for one access per cycle.

### Reading assembly

Instructions are 32-bit numbers, but people write them as **assembly**, with one line per instruction. In RISC-V assembly, the destination comes first:

```
add  x3, x1, x2      # x3 = x1 + x2
addi x1, x2, 5       # x1 = x2 + 5   (the "i" stands for immediate: a constant)
```

### The zero register

`x0` is special: it **always reads as 0**, and writes to it are ignored. That's surprisingly useful. For example, "load the constant 5 into x1" is simply `addi x1, x0, 5`, and an instruction whose result nobody needs can write it to `x0`.

### The register file

Name the {{#language_is_systemverilog}}module{{/language_is_systemverilog}}{{#language_is_spade}}entity{{/language_is_spade}} `regfile`:

| Port       | Direction | Width | Meaning                                  |
|------------|-----------|-------|------------------------------------------|
| `clk`      | input     | 1     | clock                                    |
| `rs1`      | input     | 5     | first register to read                   |
| `rs2`      | input     | 5     | second register to read                  |
| `we`       | input     | 1     | write enable                             |
| `rd`       | input     | 5     | register to write                        |
| `wdata`    | input     | 32    | value to write                           |
| `rs1_data` | output    | 32    | the value of `rs1`                       |
| `rs2_data` | output    | 32    | the value of `rs2`                       |

- Reads are **combinational**: `rs1_data` follows `rs1` within the same cycle.
- Writes happen on the rising clock edge when `we` is 1. In the cycle of the write itself, reading `rd` still returns the **old** value.

{{#language_is_systemverilog}}
An array of registers is declared like this:

```systemverilog
logic [31:0] registers [32];
```
{{/language_is_systemverilog}}
{{#language_is_spade}}
The standard library has memories. This one has 32 entries and one write port, given as an array of `(enable, address, value)`:

```spade
let registers: Memory<uint<32>, 32> = inst std::mem::clocked_memory(clk, [(we, rd, wdata)]);
let value = inst std::mem::read_memory(registers, rs1);
```

To return several outputs, use a struct with the fields **in the order of the table**, here `rs1_data` and then `rs2_data`:

```spade
struct ReadPorts {
    rs1_data: uint<32>,
    rs2_data: uint<32>,
}
// at the end of the entity:
ReadPorts$(rs1_data: ..., rs2_data: ...)
```
{{/language_is_spade}}

### Tests

The tester writes random values to all registers in a random order (including `x0`), reads them back, and then mixes reads and writes, often of the same register in the same cycle.

### Notes

- There's no reset: like in most real CPUs, registers contain garbage at power-up and programs initialize them. In a simulation, garbage shows up as `x` (unknown).
- `x0` must read as 0 even before anything was written.
