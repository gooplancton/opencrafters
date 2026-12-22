In this stage, you'll remove the **mask** from the data.

### Why there's a mask

Data can contain long runs of the same color, or things that look like a finder pattern. Both make a symbol hard to scan. So the encoder inverts some of the data modules, following one of 8 patterns. It picks the pattern that gives the best result, and stores its number in the format information.

To undo it, invert the same modules again. With `r` for the row and `c` for the column, both from 0, and integer division, a module is inverted when:

| Mask | Condition                                   |
|------|---------------------------------------------|
| 0    | `(r + c) % 2 == 0`                          |
| 1    | `r % 2 == 0`                                |
| 2    | `c % 3 == 0`                                |
| 3    | `(r + c) % 3 == 0`                          |
| 4    | `(r / 2 + c / 3) % 2 == 0`                  |
| 5    | `(r * c) % 2 + (r * c) % 3 == 0`            |
| 6    | `((r * c) % 2 + (r * c) % 3) % 2 == 0`      |
| 7    | `((r + c) % 2 + (r * c) % 3) % 2 == 0`      |

### Function patterns

The mask only applies to **data** modules. All the others keep their color. In a version 1 symbol those are:

- the three finder patterns, with the light line (the **separator**) around them: three 8x8 squares in the corners
- the timing patterns: row 6 and column 6
- both copies of the format information, and the dark module next to the second one

```
fffffffff....ffffffff
fffffffff....ffffffff
fffffffff....ffffffff
fffffffff....ffffffff
fffffffff....ffffffff
fffffffff....ffffffff
fffffffffffffffffffff
fffffffff....ffffffff
fffffffff....ffffffff
......f..............
......f..............
......f..............
......f..............
fffffffff............
fffffffff............
fffffffff............
fffffffff............
fffffffff............
fffffffff............
fffffffff............
fffffffff............
```

### Tests

The tester will run your program with the `unmask` command, on version 1 symbols with every mask:

```bash
$ ./your_program.sh unmask image.pgm
#######....##.#######
#.....#..####.#.....#
#.###.#.####..#.###.#
#.###.#.##.#..#.###.#
#.###.#.#.##..#.###.#
#.....#.#.....#.....#
#######.#.#.#.#######
........##.#.........
#.#####...#...#####..
###.#....#.....#.#..#
.....###..####.#.#.#.
##.#.#.#.##.##...#...
.....####.####....#.#
........##.#....###..
#######..##...#....#.
#.....#.####.....#..#
#.###.#.#.#...###.#.#
#.###.#.#.#.....###..
#.###.#.#..###.......
#.....#.....#..###...
#######.##.##..##.##.
```

Print the grid in the same format as `modules`, with the data modules unmasked.

### Notes

- Write a function that tells whether a module is part of a function pattern. You'll need it again in the next stage, and extend it for larger symbols later.
