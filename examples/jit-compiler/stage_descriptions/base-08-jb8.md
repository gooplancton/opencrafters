In this stage, you'll compile jumps.

### Relative jumps

Machine code jumps by a **distance**, not to an address, so your code works wherever `mmap` puts it.

**x86-64**: the distance is a signed 32-bit number of bytes, counted from the **end** of the jump. In the table, `rel32` stands for these 4 bytes, least significant first.

| Bytes           | Instruction                             |
|-----------------|-----------------------------------------|
| `48 85 c0`      | `test rax, rax`: compares `rax` with 0  |
| `e9` rel32      | `jmp`                                   |
| `0f 84` rel32   | `je`: jumps if the values were equal    |
| `0f 85` rel32   | `jne`: jumps if they were different     |

**arm64**: the distance is a signed number of **instructions** (4 bytes each), counted from the **start** of the jump, in a field of 19 or 26 bits (`imm19` and `imm26`).

| Word                                      | Instruction                             |
|-------------------------------------------|-----------------------------------------|
| `0x14000000 \| imm26`                     | `b`                                     |
| `0xb4000000 \| imm19 << 5 \| t`           | `cbz xt`: jumps if `xt` is 0            |
| `0xb5000000 \| imm19 << 5 \| t`           | `cbnz xt`: jumps if `xt` isn't 0        |

For a negative distance, only keep the bits of the field: `distance as u32 & 0x7ffff` for 19 bits.

### Jumping to code that doesn't exist yet

For a backward jump you know where the target is. For a forward jump, you don't: its code hasn't been generated. The solution is called **backpatching**:

1. Record the position of the machine code of every bytecode instruction.
2. When you generate a jump, leave its distance at 0, and write down where it is and which instruction it goes to.
3. At the end, go through that list and fill in the distances.

### Tests

```bash
$ ./your_program.sh jit triangle.jasm 10
55
```

The tester will run the same loops as before, a program with jumps over thousands of instructions, and random programs.

Then it will start a loop that would take hours, and look at the CPU's **program counter**, the address of the instruction it's running, 40 times. At least half of the time, it must be in your generated code.

### Notes

- `jz` and `jnz` look at all 64 bits. `test eax, eax` (without the `48`) only looks at the low 32.
- x86-64 also has short jumps with an 8-bit distance. They only reach 127 bytes, so don't use them for the program's own jumps.
