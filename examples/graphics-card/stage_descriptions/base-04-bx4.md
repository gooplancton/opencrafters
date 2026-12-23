In this stage, things start to move: a box bounces around the screen.

### Animation

A picture can't change while it's being drawn. Otherwise, the upper part would show the old state and the lower part the new one. That's called **tearing**, and you may have seen it in games.

The best time for changes is the blanking after the last line, when nothing is visible. So your module gets a signal `frame`, which is 1 for a single clock cycle per picture. Only then, the box moves.

### The rules

- The box is 32x32 pixels.
- After a reset, its top left corner is at (0, 0), and it moves right and down.
- In every cycle with `frame` = 1, it moves by **4** pixels horizontally and **2** pixels vertically.
- When it touches the left or right edge of the 640x480 screen, it reverses its horizontal direction. The next move then goes the other way. The same applies to the top and bottom edges and the vertical direction.

640 - 32 is a multiple of 4, and 480 - 32 a multiple of 2, so the box touches the edges exactly. It never has to stop early.

### The module

Write a module named `moving_box`:

| Port     | Direction | Width | Meaning                                           |
|----------|-----------|-------|---------------------------------------------------|
| `clk`    | input     | 1     | the clock                                         |
| `rst`    | input     | 1     | reset                                             |
| `frame`  | input     | 1     | 1 for one cycle per picture: move the box         |
| `x`, `y` | input     | 10 each | the position of the beam                        |
| `hit`    | output    | 1     | 1 if the box covers this position, otherwise 0    |

`hit` is combinational: it's the answer for the current `x` and `y`, in the same cycle.

### Tests

The tester pulses `frame` hundreds of times, looks at the box in between, and compares it with the right position. That includes the moments when it touches an edge.

### Notes

- The box needs a memory: its position and its two directions are registers.
- Between two pulses, there may be any number of cycles.
{{#language_is_systemverilog}}
- `inside` would be a nice name for the output, but it's a reserved word in SystemVerilog.
{{/language_is_systemverilog}}
{{#language_is_spade}}
- With `decl`, you can use a register before its definition. That's handy when registers depend on each other.
{{/language_is_spade}}
