In this stage, you'll list the functions in a program.

When you stop a program, the CPU only tells you a number: the address of the next instruction. To turn it into a function name, you need the program's **symbol table**.

### ELF files

Linux programs and libraries are ELF files. A file starts with a header of 64 bytes. All numbers are little-endian, and you need only these fields:

| Offset | Size | Field       | Meaning                                                       |
|--------|------|-------------|---------------------------------------------------------------|
| 0      | 4    | magic       | `7f 45 4c 46` (`\x7fELF`)                                     |
| 4      | 1    | class       | `2` for 64-bit                                                |
| 40     | 8    | `e_shoff`   | position of the section headers in the file                   |
| 60     | 2    | `e_shnum`   | number of section headers                                     |
| 62     | 2    | `e_shstrndx`| index of the section with the names of all sections           |

The file is divided into **sections**. Each section header has 64 bytes:

| Offset | Size | Field       | Meaning                                                       |
|--------|------|-------------|---------------------------------------------------------------|
| 0      | 4    | `sh_name`   | position of the name in the section for names                 |
| 4      | 4    | `sh_type`   | `8` means that the section isn't stored in the file           |
| 16     | 8    | `sh_addr`   | address in memory                                             |
| 24     | 8    | `sh_offset` | position in the file                                          |
| 32     | 8    | `sh_size`   | size in bytes                                                 |
| 40     | 4    | `sh_link`   | for symbol tables: index of the section with the symbols' names |

### Symbols

The section `.symtab` is an array of symbols with 24 bytes each:

| Offset | Size | Field      | Meaning                                                        |
|--------|------|------------|----------------------------------------------------------------|
| 0      | 4    | `st_name`  | position of the name                                           |
| 4      | 1    | `st_info`  | lower 4 bits: type, `2` is a function. Upper 4 bits: binding, `1` is global |
| 6      | 2    | `st_shndx` | index of its section, `0` if it's defined in another file      |
| 8      | 8    | `st_value` | address                                                        |
| 16     | 8    | `st_size`  | size in bytes                                                  |

Names end with a zero byte.

`strip` removes `.symtab` to make a file smaller. Libraries still need the names that other files use, so those are also in a second table, `.dynsym`, which has the same format. Use it if there's no `.symtab`.

### The command

`symbols` prints the address, the size and the name of each function that is defined in the file. Sort by address, then by name.

```bash
$ ./your_program.sh symbols ./program
0x401136 45 parse_header
0x401163 112 main
```

If the file isn't a 64-bit ELF file, print an error to stderr and exit with code 1.

### Tests

The tester will try a program, a stripped library, the Python interpreter, and a text file.

### Notes

- Compare with `nm` or `readelf -sW` if you have them.
{{#language_is_c}}
- `<elf.h>` has structs for all of these: `Elf64_Ehdr`, `Elf64_Shdr` and `Elf64_Sym`.
- Map the file into memory with `mmap`. Then you don't need to read and copy each piece.
{{/language_is_c}}
{{#language_is_rust}}
- There are crates that read ELF files, but the format is small, and you'll read more of it later. A small type that reads little-endian numbers at a position is enough.
{{/language_is_rust}}
- Files can be damaged. Check that positions are inside of the file before you read.
