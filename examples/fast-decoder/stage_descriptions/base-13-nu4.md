In this stage, you'll support **optional** fields.

### Nullable encoding

Templates mark some fields `presence="optional"`. An optional field may be **null** (no value), and FAST encodes that without spending an extra byte by shifting the values of optional fields:

| Type                   | null   | other values                                    |
|------------------------|--------|-------------------------------------------------|
| optional `uInt32/64`   | `0x80` | encoded as value **+ 1**                        |
| optional `int32/64`    | `0x80` | non-negative values encoded as value **+ 1**; negative values unchanged |
| optional `string`      | `0x80` | the empty string is `0x00 0x80`                 |

So for an optional `uInt32`, `0x80` is null, `0x81` is 0 and `0x82` is 1. For an optional `int32`, `0xff` is still -1.

### Tests

The tester will run `decode` with templates containing optional fields:

```bash
$ ./your_program.sh decode templates.xml capture.pcap
#1.1 template=12 34=48001|52=1712345678123|274=0
#2.1 template=12 34=48002|55=|274=-7
```

**Null fields are left out** of the output entirely. An empty string is printed as an empty value (`55=` above).

### Notes

- Mandatory fields never use the nullable encoding: a mandatory empty string is still `0x80`.
