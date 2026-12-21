In this stage, you'll implement the **increment** operator.

### Increment

Some fields grow by one from message to message, like `MsgSeqNum` (34) or `RptSeq` (83). The increment operator encodes them in zero bytes:

```xml
<uInt32 name="MsgSeqNum" id="34"><increment/></uInt32>
```

Increment works like copy, with one difference when the bit is 0. It uses one PMAP bit:

- bit = 1: the value is in the stream. Store it in the dictionary.
- bit = 0: the value is the **previous value + 1**, which is stored in the dictionary.
  - If the previous value is empty, the field is null.
  - If it's undefined, use the initial value (`value` attribute) and store it. Without one, an optional field is null.

Increment is only used on integer fields.

### Tests

The tester will run `decode` with templates using `increment` alongside the operators you've already built.
