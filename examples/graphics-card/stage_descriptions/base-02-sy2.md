In this stage, you'll add the signals that tell the monitor where each line and each picture starts.

### Synchronization

The monitor has no idea what your counters are doing. It only knows that a new line starts when it sees a pulse on a signal called **hsync** (horizontal synchronization), and a new picture when it sees one on **vsync** (vertical).

The pulses are in the middle of the blanking. The gap before a pulse is called the **front porch**, and the one after it the **back porch**. All these lengths are defined by a standard, and the monitor uses them to recognize the format:

|            | visible | front porch | sync pulse | back porch | total |
|------------|---------|-------------|------------|------------|-------|
| horizontal (positions) | 640 | 16 | 96 | 48 | 800 |
| vertical (lines)       | 480 | 10 | 2  | 33 | 525 |

A line, drawn over time:

```
           visible           front  sync  back
x      0 ............ 639     640    656   752 ... 799
hsync  ‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾\_____/‾‾‾‾‾‾‾‾‾
```

In this format, both signals are **active low**: they're normally 1, and 0 during the pulse.

### The module

Add three outputs to `video_timing`, after `x` and `y`:

| Port      | Direction | Width | Meaning                                                       |
|-----------|-----------|-------|---------------------------------------------------------------|
| `hsync`   | output    | 1     | 0 during the horizontal sync pulse, otherwise 1               |
| `vsync`   | output    | 1     | 0 during the vertical sync pulse, otherwise 1                 |
| `visible` | output    | 1     | 1 if `x` and `y` are inside the 640x480 picture, otherwise 0  |

They must match the `x` and `y` of the same cycle.

### Tests

The tester checks all five outputs in every cycle of a complete picture.

### Notes

- `vsync` depends only on the line. It's 0 for two entire lines, including their blanking.
- `hsync` pulses in all 525 lines, also in those that aren't visible.
