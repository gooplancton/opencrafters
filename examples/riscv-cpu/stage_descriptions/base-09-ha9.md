Your CPU now has everything a compiler needs. In this stage, it will run programs written in C and compiled with GCC.

### Two more instructions

| Instruction | Encoding                       | Meaning                                                               |
|-------------|--------------------------------|-----------------------------------------------------------------------|
| `fence`     | opcode `0001111`               | orders memory accesses between CPU cores. With a single core: do nothing |
| `ecall`     | the whole word is `0x00000073` | calls the operating system                                            |

There's no operating system here, so `ecall` means "the program is done": your CPU stops. (That's also what happens in RISC-V test suites.)

| Port     | Direction | Width | Meaning                          |
|----------|-----------|-------|----------------------------------|
| `halted` | output    | 1     | an `ecall` has retired           |

{{#language_is_spade}}
Add it at the end of your output struct.
{{/language_is_spade}}

- The `ecall` itself retires normally, with `retire_rd` = 0.
- From the next cycle on, `halted` is 1, and nothing retires or writes to memory anymore, until a reset.

### Tests

The tester first runs a short program with a `fence` and an `ecall`, followed by instructions that must not run. Then it runs five C programs compiled with `riscv64-unknown-elf-gcc -march=rv32i -O2`:

- a CRC-32 checksum
- a prime sieve
- quicksort
- a search for palindromes
- a solver for the 6-queens puzzle, which is recursive

Each one starts by clearing the registers and setting up a **stack**, the part of memory where functions keep their local variables and return addresses. By convention, `x2` (also called `sp`, for stack pointer) holds its address. Then it calls `main`, whose result ends up in `x10`. To your CPU, all of these are ordinary registers and ordinary memory.

### Notes

- If your CPU passed the previous stages, the C programs should just work. That's the point of an instruction set: the compiler doesn't need to know anything about your design.
- `halted` must be 0 before the `ecall`, so reset it.
