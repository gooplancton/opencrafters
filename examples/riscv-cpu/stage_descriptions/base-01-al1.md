Welcome! Over this challenge you'll build a real processor, one that runs programs compiled from C. The instruction set is **RV32I**, the 32-bit base of [RISC-V](https://riscv.org): about 40 simple instructions that are enough to run anything.

(If registers, clocks and waveforms are new to you, "Build your own UART" is a gentler first hardware course.)

In this stage, you'll build the **arithmetic logic unit** (ALU): the circuit that does the actual computing.

### The ALU

The ALU is **combinational**: `result` depends only on the current inputs.

| Port     | Direction | Width | Meaning              |
|----------|-----------|-------|----------------------|
| `a`      | input     | 32    | first operand        |
| `b`      | input     | 32    | second operand       |
| `op`     | input     | 4     | what to compute      |
| `result` | output    | 32    | the result           |

| `op`   | Name | `result`                                      |
|--------|------|-----------------------------------------------|
| `0000` | ADD  | `a + b`                                       |
| `1000` | SUB  | `a - b`                                       |
| `0001` | SLL  | `a` shifted left by `b[4:0]`                  |
| `0010` | SLT  | 1 if `a < b` as signed numbers, otherwise 0   |
| `0011` | SLTU | 1 if `a < b` as unsigned numbers, otherwise 0 |
| `0100` | XOR  | `a ^ b`                                       |
| `0101` | SRL  | `a` shifted right by `b[4:0]`, filling with 0 |
| `1101` | SRA  | `a` shifted right by `b[4:0]`, filling with copies of its sign bit |
| `0110` | OR   | `a \| b`                                      |
| `0111` | AND  | `a & b`                                       |

The numbers aren't arbitrary: they're made of bits you'll find in the instructions themselves, so decoding will be almost free.

### Two's complement

A register is just 32 bits. As an unsigned number, `0xffffffff` is 4294967295; as a signed one, it's -1. Addition and subtraction give the same bits either way, which is why there's only one ADD. Comparisons and right shifts don't, so they come in two versions.

### Tests

The tester tries every operation with about 50 operand pairs, including the largest and smallest numbers, and compares `result` with the correct value. When something's wrong, it shows a **waveform**: the value of every signal, cycle by cycle.

### Notes

{{#language_is_systemverilog}}
- `<` and `>>` are unsigned unless **both** operands (or, for shifts, the shifted value) are signed. That's what `$signed` and `>>>` are for.
- Shifts only use the low 5 bits of `b`.
{{/language_is_systemverilog}}
{{#language_is_spade}}
- `uint` and `int` are different types, so the comparison you get depends on the operands: `as_int()` and `as_uint()` reinterpret the same bits. `>>` fills with zeros and `>>>` with the sign bit.
- `a + b` has 33 bits, so the compiler makes you `trunc` it.
- Shifts only use the low 5 bits of `b`.
{{/language_is_spade}}
