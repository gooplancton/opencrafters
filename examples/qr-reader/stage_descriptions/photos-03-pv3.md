In this stage, you'll read symbols that were photographed from the side instead of straight on. Parts that are further away look smaller, and the square becomes an irregular quadrilateral.

### Perspective transforms

Rotating, moving and scaling keep parallel lines parallel, but a camera doesn't. A **perspective transform** (or homography) describes what it does. It maps a point (x, y) in the symbol to a point (u, v) in the image with 8 numbers:

```
u = (a·x + b·y + c) / (g·x + h·y + 1)
v = (d·x + e·y + f) / (g·x + h·y + 1)
```

If you know where a point ends up, you get two equations. Multiply by the denominator, and they're linear in the 8 unknowns:

```
a·x + b·y + c - g·x·u - h·y·u = u
d·x + e·y + f - g·x·v - h·y·v = v
```

So **four** points give 8 equations with 8 unknowns. Solve them with **Gaussian elimination**: use one equation to remove an unknown from all the others, and repeat until each equation has only one left.

### The fourth point

You already have three points: the centers of the finder patterns. The fourth is the center of the alignment pattern in the bottom right, which is 6.5 modules from the right and the bottom edge. This is what alignment patterns are for.

To find it:

1. Estimate where it would be without perspective, using the method from the previous stage. In this challenge, it's never more than 4 modules away from there.
2. Around that point, look for the place that looks most like an alignment pattern: compare the 25 modules around it with what they should be.

The data can contain something that looks similar. If the result doesn't make sense, try the next best place.

### Tests

The tester will run the `decode` command on symbols of versions 2 to 6, rotated and in perspective:

```bash
$ ./your_program.sh decode photo.pgm
https://robot/label
```

### Notes

- For the transform, use coordinates in modules: the center of the top left finder pattern is at (3.5, 3.5), and the module in row `r` and column `c` is at (`c + 0.5`, `r + 0.5`).
- Perspective makes your estimate of the version less precise, because the module size isn't the same everywhere. Check it with the timing patterns.
- When you solve the equations, swap rows if needed so that you never divide by (almost) zero.
- Symbols of version 1 don't have an alignment pattern. The tester only rotates those.
- When a test fails, the tester shows where the patterns really are.
