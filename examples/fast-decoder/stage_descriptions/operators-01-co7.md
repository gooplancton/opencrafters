In this stage, you'll implement FAST's first two **field operators**: constant and default.

### Field operators

So far every field value was in the stream. Operators let the encoder skip values the decoder can work out by itself. A field's operator is a child element in the template:

```xml
<string name="MessageType" id="35">
  <constant value="X"/>
</string>
<uInt32 name="MarketDepth" id="264">
  <default value="10"/>
</uInt32>
```

Most operators use a bit of the **presence map**. Fields consume PMAP bits in template order, right after the template identifier's bit.

### Constant

The value is always the `value` attribute, and nothing is ever in the stream.

- **Mandatory** constant: uses **no** PMAP bit; the field always has the constant value.
- **Optional** constant: uses one PMAP bit: 1 means the field has the constant value, 0 means null.

### Default

Uses one PMAP bit:

- bit = 1: the value is in the stream (with the nullable encoding if the field is optional).
- bit = 0: the value is the `value` attribute. An optional field may have `<default/>` with no `value` attribute: then bit 0 means null. (`value=""` on a string is something else: the value is the empty string.)

### An example

Take a template with a `MsgSeqNum` field (34) without an operator, followed by the two fields above. Here are two messages:

```
c0 8c 85        PMAP 1000000    template=12 34=5|35=X|264=10
e0 8c 85 94     PMAP 1100000    template=12 34=5|35=X|264=20
```

`8c` is the template identifier (12) and `85` is `MsgSeqNum` (5). Only `MarketDepth` uses a PMAP bit, the second one. In the first message it's 0, so the default value is used. In the second one it's 1, and the value is in the stream: `94` is 20.

### Truncated presence maps

With more operators, presence maps get longer. An encoder may drop trailing PMAP bytes whose bits are all 0, so when you need a bit beyond the end of the presence map, it's **0**.

### Tests

The tester will run `decode` with templates using `constant` and `default` operators. The output format doesn't change.

### Notes

- Operators are only used on integer and string fields in this challenge, never on decimals.
- Fields without an operator still don't use a PMAP bit.
