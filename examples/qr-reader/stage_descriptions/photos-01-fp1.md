Until now, symbols were perfectly straight and alone in the image. A camera doesn't work like that. In this extension you'll read symbols from (simulated) photos. In this stage, you'll find the finder patterns.

### Why finder patterns look like that

Draw a line through the center of a finder pattern:

```
#######
#.....#
#.###.#
#.###.#  ->  # . ### . #  ->  1 : 1 : 3 : 1 : 1
#.###.#
#.....#
#######
```

The dark and light runs always have the proportions **1:1:3:1:1**, and that's true at **any angle**. The mask is chosen to keep this pattern out of the rest of the symbol as much as possible.

### Finding them

1. Go through every row of the image and divide it into dark and light runs. Look for 5 runs, starting with a dark one, that have these proportions. Allow for some error: with small modules, a run can easily be a pixel too long or too short.
2. For each match, check the vertical line through the middle of the center run. It must have the same proportions.
3. Repeat the horizontal check at the center you found vertically, to get a more precise position.
4. Several rows go through the same finder pattern. Combine matches that are close together.

Sometimes more than three candidates are left. The data is almost random, so a few modules can have the same proportions by accident, both horizontally and vertically. Allowing for some error makes that more likely. Before you throw a candidate away, compare the evidence: how much of a real finder pattern do you see when you go through the image row by row, and how much of an accidental one?

### Which one is which

The three centers form a right triangle with two equal sides. The top left finder pattern is at the right angle, opposite the longest side.

To tell the other two apart, use the cross product. With `u` from the top left to one of them, and `v` from the top left to the other one:

```
cross = u.x * v.y - u.y * v.x
```

In an image, `y` points **down**. If the cross product is positive, `u` points to the top right finder pattern and `v` to the bottom left one.

### Tests

The tester will run your program with the `finders` command, on symbols of versions 1 to 5 at different angles:

```bash
$ ./your_program.sh finders photo.pgm
top left: 166,178
top right: 69,172
bottom left: 171,81
```

Print the center of each finder pattern in pixels. "Top left" is about the symbol itself: when the symbol is upside down, its top left finder pattern is at the bottom right of the image. Your answer can be up to one module off, and you can print decimals.

### Notes

- There are other dark shapes in the image, outside of the quiet zone, so the bounding box from the earlier stages doesn't help anymore.
- Modules are 5 to 7 pixels wide, and not a whole number of pixels.
- One threshold for the whole image is still enough.
