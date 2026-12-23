In this stage, you'll detect **edges**: the moment a signal changes from 0 to 1.

### Remembering the past

A register delays a signal by one cycle. Keep a copy of `signal` from the previous cycle, and compare it with the current one:

| previous | current | meaning      |
|----------|---------|--------------|
| 0        | 1       | rising edge  |
| 1        | 0       | falling edge |
| equal    | equal   | no change    |

Name your circuit `edge_detect`:

| Port     | Direction | Width | Meaning                                   |
|----------|-----------|-------|-------------------------------------------|
| `clk`    | input     | 1     | clock                                     |
| `rst`    | input     | 1     | synchronous reset (previous value = 0)    |
| `signal` | input     | 1     | the signal to watch                       |
| `rise`   | output    | 1     | 1 in the cycle where `signal` went 0 → 1  |

```
signal ____‾‾‾‾‾‾‾‾‾‾‾‾________‾‾‾‾‾‾‾‾
rise   ____‾‾‾‾________________‾‾‾‾____
```

`rise` is combinational: `signal AND NOT previous`. It goes high in the **same** cycle `signal` does, not one cycle later.

### Tests

The tester toggles `signal` randomly and checks `rise` every cycle.

### Notes

- A UART receiver will use this idea to notice the start of a byte: the line falling from 1 to 0.
