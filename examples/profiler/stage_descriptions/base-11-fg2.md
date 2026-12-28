In this stage, you'll draw a **flame graph**, which shows a complete profile in one picture.

### How to read one

Each box is a function. Its width is its share of the samples, and the boxes above it are the functions it called:

```
           [ read           ]
[ draw    ][ parse                ]
[ main                            ]
```

The x-axis isn't time: boxes are sorted by name, so that the same calls are next to each other and can be merged. Wide boxes with nothing above them are where the time goes. Brendan Gregg invented these graphs in 2011, when he was looking for a problem in MySQL and had too many stacks to read.

### Building it

1. Build a tree from the stacks. Each node has a name, a count, and children. Every line adds its count to all nodes on its path.
2. Draw the tree from the bottom. The children of a node start at its left edge, one after the other, sorted by name (by bytes).

If the children don't fill the whole width, the rest is the node's self time.

### The format

`flamegraph` writes an SVG picture to stdout. It's a text format for graphics, and any browser shows it:

```xml
<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="54">
<g><title>main (100 samples, 100.0%)</title><rect x="0" y="36" width="1200" height="18" fill="orange"/><text x="3" y="49">main</text></g>
<g><title>draw (40 samples, 40.0%)</title><rect x="0" y="18" width="480" height="18" fill="orange"/><text x="3" y="31">draw</text></g>
</svg>
```

- The width for all samples is **1200**.
- Each box is a `<g>` with a `<title>` and a `<rect>`. Browsers show the title when you point at the box. It has exactly this form: `name (40 samples, 40.0%)`.
- `y` grows downwards. The bottom of a box (`y + height`) is where the box of its caller starts.
- `<text>`, colors and the height of boxes are up to you. Leave out the text if it doesn't fit.
- You can leave out boxes that are narrower than half a pixel.
- In XML, write `&lt;` for `<`, `&gt;` for `>` and `&amp;` for `&`.

### Tests

The tester will read your SVG, and check the title, position and width of each box, for a small example and a random profile.

### Notes

- Profile one of your own programs, and open the result in a browser:

```bash
./your_program.sh stacks -o profile.txt -- ./program
./your_program.sh flamegraph profile.txt > flame.svg
```

Congratulations: you've built a complete profiler! The extensions make it work with optimized programs, show source lines, and help you find out *why* something is slow.
