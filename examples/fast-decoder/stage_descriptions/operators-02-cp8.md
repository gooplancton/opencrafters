In this stage, you'll implement the **copy** operator, and with it the **dictionary** of previous values.

### The dictionary

Market data repeats itself: consecutive messages often carry the same symbol, date or trading session. FAST decoders keep a **dictionary** holding the previous value of each field, so the encoder can say "same as last time" with a single PMAP bit.

In this challenge, the dictionary:

- is keyed by **field name**, and shared by all templates
- starts **empty at the beginning of every packet**, so packets can be decoded independently (that's why a gap doesn't break the following packets)

Each entry is in one of three states: **undefined** (never assigned in this packet), **assigned** a value, or **empty** (assigned null).

### Copy

```xml
<string name="Symbol" id="55"><copy/></string>
<uInt32 name="TradeDate" id="75"><copy value="20250117"/></uInt32>
```

Copy uses one PMAP bit:

- bit = 1: the value is in the stream (nullable encoding if optional). Store it in the dictionary, nulls included (the entry becomes empty).
- bit = 0: the value is the previous value from the dictionary:
  - assigned: use that value
  - empty: the field is null
  - undefined: use the `value` attribute (the **initial value**), and store it in the dictionary. Without an initial value, an optional field is null.

For example, these are the values of an optional `Symbol` field with `<copy/>` in four messages of one packet:

| PMAP bit | In the stream | Value             | Dictionary entry afterwards |
|----------|---------------|-------------------|-----------------------------|
| 1        | `45 53 5a b5` | `ESZ5`            | assigned `ESZ5`             |
| 0        |               | `ESZ5`            | assigned `ESZ5`             |
| 1        | `80`          | null              | empty                       |
| 0        |               | null              | empty                       |

### Tests

The tester will run `decode` with templates using `copy` (as well as `constant` and `default`).

### Notes

- Only fields with operators that use the dictionary (copy, and increment and delta in the next stages) read or write it.
- The template identifier you handled earlier works exactly like a copy field with its own dictionary entry.
