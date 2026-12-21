In this stage, you'll implement the **delta** operator.

### Delta

Prices, sizes and timestamps change by small amounts. The delta operator transmits the **difference** from the previous value, which usually fits in a byte or two:

```xml
<uInt32 name="SettlDate" id="64"><delta/></uInt32>
```

Delta does **not** use a PMAP bit: there is always a delta in the stream.

1. Read the delta as a **signed** integer, even for unsigned fields. For optional fields it uses the nullable signed encoding: if it's null, the field is null and the dictionary is left unchanged.
2. Find the base: the previous value from the dictionary if it has one, otherwise the initial value (`value` attribute), otherwise `0`.
3. The value is `base + delta`. Store it in the dictionary.

Delta is only used on integer fields in this challenge.

### Tests

The tester will run `decode` with templates using every operator: `constant`, `default`, `copy`, `increment` and `delta`.

### Notes

- A delta can be negative even when the field is unsigned: the value goes down.
