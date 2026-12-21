In this stage, you'll decode **decimal** fields such as prices.

### Decimals

Floating point numbers can't represent prices like `0.1` exactly, so FAST encodes a decimal as two integers:

```
value = mantissa × 10^exponent
```

It's encoded as the **exponent** (a signed integer) followed by the **mantissa** (a signed 64-bit integer). For example `4501.25` is exponent `-2`, mantissa `450125`: `0xfe` (exponent) then `0x1b 0x3c 0xcd` (mantissa).

An optional decimal is null when its exponent is null: the exponent uses the nullable encoding (`0x80` means null, and then **there's no mantissa**). The mantissa itself is never nullable.

### Tests

The tester will run `decode` with templates containing decimal fields:

```bash
$ ./your_program.sh decode templates.xml capture.pcap
#1.1 template=12 34=48001|270=4501.25|451=-0.375|332=12000
```

Print decimals exactly, as plain decimal numbers:

| exponent | mantissa | printed  |
|----------|----------|----------|
| -2       | 450125   | `4501.25`|
| -3       | -375     | `-0.375` |
| 3        | 12       | `12000`  |
| -2       | 1200     | `12`     |
| -4       | 0        | `0`      |

No exponent notation and no trailing zeros after the decimal point (and no point if nothing follows it).

### Notes

- Don't convert to floating point: build the string from the mantissa's digits.
