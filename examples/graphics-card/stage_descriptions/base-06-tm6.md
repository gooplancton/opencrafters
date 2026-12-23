You have a picture. Now it needs to get through a cable. In this stage, you'll start with **TMDS**, the encoding that HDMI and DVI use.

### Why not just send the bits?

A pixel has 24 bits. HDMI sends red, green and blue through a pair of wires each, one bit after the other. That's more than 200 million bits per second per pair, and this is the slowest format there is. At such speeds, a cable isn't a perfect wire anymore. Every change from 0 to 1 or back causes interference, and blurs the bits around it.

So the first idea is: transform each byte so that it has **fewer changes**, called **transitions**. "TMDS" stands for *transition-minimized differential signaling*.

### Describing the changes

`01010101` has the most transitions possible. TMDS avoids that by giving the bits another meaning. A data bit no longer says what the *value* on the wire is, but whether the value *changes*. For example, a 1 can mean "change", and a 0 "stay the same". Then a byte with few ones has few transitions. For a byte with many ones, the opposite meaning is better.

So the result `q` starts with the lowest data bit. Every further bit combines the **previous result bit** with the next data bit. The two meanings are two ways to do that:

```
XOR:    q[0] = data[0]        q[i] = q[i-1] XOR  data[i]      for i = 1 to 7
XNOR:   q[0] = data[0]        q[i] = q[i-1] XNOR data[i]      for i = 1 to 7
```

XNOR is an inverted XOR: 1 if both bits are the same. With XOR, there's a transition wherever the data has a 1. With XNOR, wherever it has a 0. So for data with many ones, XNOR is better, and for data with many zeros, XOR.

The monitor must know which one it was. That's why there's a ninth bit: `q[8]` is 1 for XOR and 0 for XNOR.

### The rule

Use **XNOR** if `data` has more than four ones, or if it has exactly four ones and `data[0]` is 0. Otherwise, use **XOR**.

For example, `11110001` has five ones, so it's XNOR. From the lowest bit up, the result is 1, 0, 1, 0, 0, 0, 0, 0, and then 0 for the ninth bit: `q` is `000000101`.

### The module

Write a combinational module named `tmds_minimize`:

| Port   | Direction | Width | Meaning              |
|--------|-----------|-------|----------------------|
| `data` | input     | 8     | a byte               |
| `q`    | output    | 9     | the transformed byte |

### Tests

The tester tries all 256 bytes. When you pass, it shows how many transitions you've saved on average.

### Notes

- Counting ones in hardware means adding up eight 1-bit numbers. Make sure that the sum has enough bits.
{{#language_is_systemverilog}}
- If `q[i]` depends on `q[i-1]` of the same vector, some tools warn about a combinational loop (`UNOPTFLAT` in Verilator). It isn't one, since each bit only depends on lower ones.
{{/language_is_systemverilog}}
{{#language_is_spade}}
- You can also see it like this: with XOR, `q[i]` is the XOR of all data bits from 0 to `i`. What does XNOR change about that?
- `a.concat(b)` puts `a` in front of (above) the bits of `b`.
{{/language_is_spade}}
