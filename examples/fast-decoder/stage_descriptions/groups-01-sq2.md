In this stage, you'll decode **sequences**, FAST's encoding of FIX repeating groups.

### Repeating groups

FIX messages often repeat a group of fields: a market data incremental refresh (`35=X`) carries a list of book updates, each with an action, entry type, price and size. In FIX text that's a count tag followed by the repeated fields:

```
268=2|279=0|269=0|270=4501.25|279=1|269=1|270=4501.5
```

### Sequences

In a template, a repeating group is a `<sequence>`:

```xml
<sequence name="MDEntries">
  <length name="NoMDEntries" id="268"/>
  <uInt32 name="MDUpdateAction" id="279"/>
  <string name="MDEntryType" id="269"/>
  <decimal name="MDEntryPx" id="270"/>
</sequence>
```

1. Read the **length**: a mandatory unsigned integer, with no operator and no PMAP bit.
2. Then decode the sequence's fields that many times, once per entry, in order.

In this stage, the fields inside sequences don't use presence map bits (no operator, delta, or mandatory constants). Operators inside sequences share the same dictionary as the rest of the message, so a delta continues from the previous entry.

### Tests

The tester will run `decode` with templates containing sequences:

```bash
$ ./your_program.sh decode templates.xml capture.pcap
#1.1 template=12 34=48001|268=2|279=0|269=0|270=4501.25|279=1|269=1|270=4501.5
#2.1 template=12 34=48002|268=0
```

Print the length as a regular field (`268=<count>`), then the fields of every entry in order. A sequence can be empty (`268=0`).
