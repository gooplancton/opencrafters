In this stage, you'll turn the image into the grid of squares that a QR code really is. These squares are called **modules**.

### The size of a module

The three big squares in the corners are the **finder patterns**. They're always 7x7 modules:

```
#######
#.....#
#.###.#
#.###.#
#.###.#
#.....#
#######
```

The top row of the top left one is a line of 7 dark modules, followed by a light one. So the first run of dark pixels in the top row of the symbol is 7 modules long. Divide its length by 7 to get the size of a module.

### The size of the symbol

QR codes come in 40 sizes, called **versions**. Version 1 has 21x21 modules, and each version adds 4 modules per side:

```
size = 17 + 4 * version
```

### Sampling

You know where the symbol starts and how big its modules are, so you can look up the color of every module. Look at the pixel in the **center** of the module, as far away from its neighbors as possible.

### Tests

The tester will run your program with the `modules` command:

```bash
$ ./your_program.sh modules image.pgm
#######..#.#..#######
#.....#...##..#.....#
#.###.#.#.###.#.###.#
#.###.#.#..##.#.###.#
#.###.#.#####.#.###.#
#.....#.##..#.#.....#
#######.#.#.#.#######
........#..##........
#.#####..##.#.#####..
.####.......#....##.#
#..#.###.###.#...###.
.#...#.#..#..#.#.##..
#..#.#######.#.#....#
........#..##..###...
#######...#.#.##..##.
#.....#.#.###..#.##.#
#.###.#.###.#.#.#...#
#.###.#.#.###..###...
#.###.#.##.#.#.#..#..
#.....#..#......###..
#######.#..#....#..#.
```

Print one line per row, with `#` for dark modules and `.` for light ones. The tester uses versions 1 to 6. Modules are 3 pixels wide or more.

### Notes

- In this stage and the following ones, symbols are upright and modules are a whole number of pixels wide.
- This grid is all you need until you get to photos. Store it in a structure that later stages can use.
