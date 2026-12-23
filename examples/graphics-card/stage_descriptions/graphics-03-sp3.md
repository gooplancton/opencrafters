In this stage, you'll build **sprites**: the player, the enemies and everything else that moves freely in front of the background.

### Sprites

A sprite is a small image with a position. Here it has 16x16 pixels, in the same format as a tile. Color 0 has a special meaning: it's **transparent**, so you can see what's behind.

There are four sprites. They arrive together in one input with 128 bits, 32 per sprite. Sprite 0 is in the lowest bits:

| Bits       | Meaning                                                |
|------------|--------------------------------------------------------|
| 0 to 9     | the column of its left edge                            |
| 10 to 19   | the line of its top edge                               |
| 20 to 25   | the number of its image                                |
| 26         | 1 to flip the image horizontally (left becomes right)  |
| 27         | 1 if the sprite is enabled, 0 to hide it               |
| 28 to 31   | unused                                                 |

If several sprites cover a pixel, the one with the **lowest number** wins, unless it's transparent at that pixel. Then it's the next one's turn.

### Not enough time

The images are in a memory again, with 16 lines per image and 64 bits per line. But there's a new problem: at one position, there can be four sprites, and you can only read **one** address per cycle.

The solution is a trick that real consoles used. After each visible line, there are 160 cycles of blanking in which nothing is drawn. That's plenty of time to prepare the next line: read the right line of each sprite's image, one sprite per cycle, and keep them in registers. While the line is being drawn, all four are ready.

```
x      0 ........................ 639 | 640 ........ 799
       draw line y with the registers | load line y+1
```

A real console has far more sprites, but the blanking isn't longer. That's why many old games flicker when there are too many characters next to each other: each line can only show a few.

### The module

Write a module named `sprite_layer`:

| Port          | Direction | Width | Meaning                                            |
|---------------|-----------|-------|----------------------------------------------------|
| `clk`         | input     | 1     | the clock                                          |
| `x`, `y`      | input     | 10 each | the position of the beam, from `video_timing`    |
| `sprites`     | input     | 128   | the four sprites                                   |
| `sprite_row`  | input     | 64    | the line of an image at `sprite_addr`              |
| `sprite_addr` | output    | 10    | image number x 16 + line of the image (0 to 15)    |
| `opaque`      | output    | 1     | 1 if a sprite has a visible pixel here, otherwise 0 |
| `color`       | output    | 4     | its color, if `opaque` is 1                        |

`opaque` and `color` belong to the `x` and `y` of the same cycle.

### Tests

The tester lets the beam run over the screen, starting in line 524, and draws your sprites in front of a checkerboard. There are four scenes: a single sprite, four sprites, overlapping ones, and some that are partly outside the screen or start in line 0.

`sprites` doesn't change within a scene.

### Notes

- Which line comes after line 524?
- Not every sprite is in every line. What should its register contain if it isn't?
- There's no reset. The registers are loaded before the first line that's tested.
- `x - left edge` is the column inside the sprite, but only if it's between 0 and 15. With unsigned numbers, a negative result wraps around and becomes a large one, so a single comparison is enough.
{{#language_is_spade}}
- In Spade, the difference of two 10-bit numbers has 11 bits. A negative result is still a large number.
{{/language_is_spade}}
