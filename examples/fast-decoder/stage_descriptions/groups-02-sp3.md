In this stage, you'll decode sequences whose fields use presence map bits.

### Presence maps in sequences

When any field inside a sequence uses an operator that needs a PMAP bit (default, copy, increment, or an optional constant), **each entry starts with its own presence map**, right before the entry's fields. Those fields take their bits from the entry's presence map, not from the message's. The entry's presence map has no template identifier bit.

If no field in the sequence needs a PMAP bit, entries have no presence map at all (that's what you implemented in the previous stage).

For example, with this sequence:

```xml
<sequence name="MDEntries">
  <length name="NoMDEntries" id="268"/>
  <string name="MDEntryType" id="269"><copy/></string>
  <uInt32 name="RptSeq" id="83"><increment/></uInt32>
</sequence>
```

every entry is `<entry PMAP> [MDEntryType if its bit is 1] [RptSeq if its bit is 1]`, and the dictionary carries values from one entry to the next.

### Tests

The tester will run `decode` with templates whose sequences use every operator. The output format doesn't change.

Congratulations: once this passes, your decoder handles the FAST features most exchange feeds rely on!
