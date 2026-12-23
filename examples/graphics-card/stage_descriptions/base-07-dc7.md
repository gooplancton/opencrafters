In this stage, you'll complete the encoding of pixels, with a tenth bit that keeps the cable balanced.

### Balance

If you send many more ones than zeros, the average voltage on the wire drifts up. The receiver then finds it harder to tell a 0 from a 1. Sending about as many ones as zeros prevents that. This is called **DC balance**.

A single byte can't always be balanced, but the encoder can look at the past: if there were too many ones so far, it **inverts** the next byte if that helps. The tenth bit tells the monitor whether it did.

### The rule

Two numbers decide:

- **`balance`**: how many more ones than zeros were sent so far. It's negative if there were more zeros. It starts at 0 and is stored in a register.
- **`excess`**: how many more ones than zeros there are in `q[7:0]`, the lower 8 bits from the previous stage.

Then:

| Situation                                              | Invert?                         |
|--------------------------------------------------------|---------------------------------|
| `balance` is 0, or `excess` is 0                       | yes if `q[8]` is 0, otherwise no |
| `balance` and `excess` are both positive, or both negative | yes                         |
| one is positive, the other one negative                | no                              |

The word consists of:

```
word[9]    1 if inverted, otherwise 0
word[8]    q[8], never inverted
word[7:0]  q[7:0], or the inverted bits
```

Finally, add the ones minus the zeros of the **entire** 10-bit word to `balance`.

An example with a new encoder: the byte `00` becomes `q` = `100000000`. The balance is 0 and `q[8]` is 1, so it isn't inverted: `0100000000`. That's 1 one and 9 zeros, so the balance is -8. For the next `00`, `excess` is -8 too, so it's inverted: `1111111111`. Now the balance is -8 + 10 = 2.

### The module

Write a module named `tmds_encoder`:

| Port      | Direction | Width | Meaning                                        |
|-----------|-----------|-------|------------------------------------------------|
| `clk`     | input     | 1     | the clock, one byte per cycle                  |
| `rst`     | input     | 1     | reset: sets the balance to 0                   |
| `visible` | input     | 1     | always 1 in this stage, except during a reset  |
| `control` | input     | 2     | for the next stage                             |
| `data`    | input     | 8     | the byte                                       |
| `word`    | output    | 10    | the encoded byte, **one cycle later**          |

`word` comes from a register: the word for the `data` of one cycle appears after the next clock edge. The calculation is long, and the register gives it a full clock cycle, before the next part of the circuit uses the result.

### Tests

The tester sends repeated and random bytes, and compares every word. One wrong decision changes the balance, and with it many words after that, so look at the **first** difference.

### Notes

- `balance` stays between -8 and 8, and is always even.
- During a reset, `word` can be anything.
{{#language_is_systemverilog}}
- Declare signals that can be negative as `signed`. If only one operand of a comparison is signed, SystemVerilog treats both as unsigned.
{{/language_is_systemverilog}}
{{#language_is_spade}}
- `int` is a signed number. `count.as_int()` reinterprets the same bits, so add a zero on top first (`zext`), or a large count becomes negative.
{{/language_is_spade}}
