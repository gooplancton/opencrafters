In this stage, you'll build the background of a video game: a colorful landscape that's larger than the screen, and scrolls smoothly.

### Tiles

Game consoles used the idea of the text screen for graphics. Instead of characters, a map contains **tiles**: grass, bricks, a piece of a cloud. A few of them, repeated many times, make up a whole world.

Here, a tile has 16x16 pixels, and each pixel is a 4-bit number. It stands for one of 16 colors in a **palette**. (The tester has the palette. Your module only outputs the number.)

The map is 64 tiles wide and 32 high. That's 1024x512 pixels, more than fits on the screen.

### Scrolling

The screen is a window into the map. `scroll_x` and `scroll_y` say where its top left corner is:

```
map   +-----------------------------------+
      |        scroll_x                   |
      |<--------->+----------------+      |
      |           |                |      |
      |           |     screen     |      |
      |           |                |      |
      |           +----------------+      |
      +-----------------------------------+
```

At the edge of the map, it starts again on the opposite side. So a game can scroll forever, and replace the columns that are out of sight.

To move the whole landscape by a pixel, a program only has to change one number. This is how consoles with very slow processors could have fast games.

### Memories

| Memory | Address                                     | Value                                       |
|--------|---------------------------------------------|---------------------------------------------|
| map    | row (0 to 31) x 64 + column (0 to 63)       | the number of a tile                        |
| tiles  | tile number x 16 + line of the tile (0 to 15) | 16 pixels with 4 bits each, the leftmost one in the **highest** bits |

As before, you get the value in the same cycle.

### The module

Write a combinational module named `tile_layer`:

| Port        | Direction | Width | Meaning                               |
|-------------|-----------|-------|---------------------------------------|
| `x`, `y`    | input     | 10 each | the position of the beam            |
| `scroll_x`  | input     | 10    | how far to the right the window is    |
| `scroll_y`  | input     | 9     | how far down the window is            |
| `tile`      | input     | 8     | the tile number at `map_addr`         |
| `tile_row`  | input     | 64    | the line of pixels at `tile_addr`     |
| `map_addr`  | output    | 11    | an address in the map                 |
| `tile_addr` | output    | 12    | an address in the tile memory         |
| `color`     | output    | 4     | the color number of this pixel        |

### Tests

The tester draws a random landscape three times: without scrolling, scrolled a little, and scrolled so far that the edges of the map are visible.

### Notes

- Which position **in the map** is the beam at? Once you have that, the rest is similar to the text screen.
{{#language_is_systemverilog}}
- All sizes are powers of two. What happens to a number with 10 bits when it gets larger than 1023?
{{/language_is_systemverilog}}
{{#language_is_spade}}
- All sizes are powers of two. In Spade, the sum of two 10-bit numbers has 11 bits, so it can be larger than 1023. Which column of the map does such a sum stand for?
{{/language_is_spade}}
