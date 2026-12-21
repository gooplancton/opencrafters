In this stage, you'll parse the **templates** that describe FAST messages.

### Templates

A FAST template lists, in order, the fields of a message. Feeds publish their templates as XML. Here's an excerpt:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<templates xmlns="http://www.fixprotocol.org/ns/fast/td/1.1">
  <template name="MDIncRefresh" id="12">
    <uInt32 name="MsgSeqNum" id="34"/>
    <uInt64 name="SendingTime" id="52"/>
    <string name="Symbol" id="55" presence="optional"/>
    <decimal id="270" name="MDEntryPx"/>
  </template>
  <template name="SecurityStatus" id="350">
    ...
  </template>
</templates>
```

- A `<template>` has a `name` and an `id`: the template identifier you decoded in the previous stage.
- Each field element's tag is its **type**: `uInt32`, `int32`, `uInt64`, `int64`, `string` or `decimal`.
- A field's `id` is its **FIX tag** (34 is MsgSeqNum in FIX), and `name` its FIX name.
- `presence` is `mandatory` (the default when absent) or `optional`.

In later stages, fields will also contain **operator** elements, like `<copy/>`, and templates may contain `<sequence>` elements. Your parser should already be ready for nested elements.

The XML in this challenge is simple: an `<?xml ...?>` declaration, elements with double-quoted attributes in any order, and whitespace between elements. No comments, CDATA or entities.

### Tests

The tester will run your program with the `templates` command:

```bash
$ ./your_program.sh templates templates.xml
template 12 MDIncRefresh
  uInt32 MsgSeqNum id=34
  uInt64 SendingTime id=52
  string Symbol id=55 optional
  decimal MDEntryPx id=270
template 350 SecurityStatus
  uInt32 MsgSeqNum id=34
```

Print each template in file order (`template <id> <name>`), then its fields in order, indented by two spaces: type, name, `id=<tag>`, and ` optional` for optional fields.

### Notes

- In Rust, you can write a small parser by hand (find `<` and `>`, split attributes), or use a crate such as `quick-xml`.
