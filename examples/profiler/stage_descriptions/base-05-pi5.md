In this stage, you'll handle code that isn't where the file says.

### Random addresses

Most programs today are **position-independent** (PIE). Their addresses in the file start near 0, and the kernel loads them at a random place, which makes attacks harder. Libraries always worked like this, since nobody knows in advance which ones a program will use.

`/proc/<pid>/maps` lists what's in the memory of a process:

```
55d0c8a14000-55d0c8a15000 r--p 00000000 fd:01 1234   /home/me/program
55d0c8a15000-55d0c8a16000 r-xp 00001000 fd:01 1234   /home/me/program
7f3b1c228000-7f3b1c3bd000 r-xp 00028000 fd:01 5678   /usr/lib/libc.so.6
start        end          mode offset               file
```

Only mappings with an `x` in their mode have code.

### From memory to the file

1. Find the mapping that contains the address.
2. `address - start + offset` is the **position in the file**.
3. Symbols don't use positions, but the file's own addresses. **Segments** connect the two. The ELF header has the position of the segment headers at offset 32 (8 bytes), and their number at offset 56 (2 bytes). Each one has 56 bytes:

| Offset | Size | Field      | Meaning                                    |
|--------|------|------------|--------------------------------------------|
| 0      | 4    | `p_type`   | `1` (`PT_LOAD`) is a part to load          |
| 8      | 8    | `p_offset` | position in the file                       |
| 16     | 8    | `p_vaddr`  | address                                    |
| 32     | 8    | `p_filesz` | size in the file                           |

Find the `PT_LOAD` segment that contains the position. The address is `position - p_offset + p_vaddr`.

In many files, positions and addresses of code are the same, and step 3 seems unnecessary. Don't rely on it.

### The command

`snapshot` gets a second line with the name of the file, without directories:

```
function: parse_header
module: program
```

Print `??` for anything you can't find. Now this also works for programs without `-no-pie`.

### Tests

The tester will run a position-independent program, and one that spends its time in a library. The library is stripped, and the addresses of its code are different from the positions in the file.

### Notes

- Some mappings have no file, such as `[vdso]`, a small piece of code from the kernel.
- A program can load more libraries at any time. If you don't find an address, read the `maps` file again.
- Keep the files you've read, by path. You don't want to read the C library's symbols for each sample.
