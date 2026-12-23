In this stage, you'll connect your three modules, and get a complete video signal.

### Layers

Your modules all look at the same beam position. For each pixel, a chain of decisions picks the winner. From front to back:

1. If the position isn't visible: black. Monitors expect it, and old ones even used the blanking to measure how dark black is.
2. If the box covers it: orange, which is `r` = 255, `g` = 128, `b` = 0.
3. Otherwise: the color bars.

This is how layers work in hardware. Nothing is painted over, the front layer simply gets asked first.

### Moving the box

`moving_box` needs its `frame` pulse, once per picture and during the blanking. You already have everything to find a good moment: use the position right after the visible lines, `x` = 0 and `y` = 480.

### The module

Write a module named `test_card`:

| Port          | Direction | Width  | Meaning                                  |
|---------------|-----------|--------|------------------------------------------|
| `clk`         | input     | 1      | the clock                                |
| `rst`         | input     | 1      | reset                                    |
| `r`, `g`, `b` | output    | 8 each | the color of the current pixel           |
| `hsync`       | output    | 1      | as in `video_timing`                     |
| `vsync`       | output    | 1      | as in `video_timing`                     |
| `visible`     | output    | 1      | as in `video_timing`                     |

All outputs must belong to the same position. After a reset, the picture starts at the top left corner.

{{#language_is_systemverilog}}
To use a module inside another one, create an **instance** of it, and connect each port to a signal:

```systemverilog
color_bars bars (.x(x), .r(bar_r), .g(bar_g), .b(bar_b));
```
{{/language_is_systemverilog}}
{{#language_is_spade}}
To use an `entity` inside another one, create an **instance** of it with `inst`. A `fn` is called without `inst`. Either way, you get its struct, and can use the fields:

```spade
let position = inst video_timing(clk, rst); // then position.x, position.y, ...
```
{{/language_is_spade}}

### Tests

The tester records two complete pictures, and checks the sync signals and every pixel. The box must have moved in the second one.

### Notes

- With an analog converter for the colors, this would be a working VGA card. But we want to go digital.
