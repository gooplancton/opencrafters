Up to now, one request was one record. In this stage, you'll handle everything else: HTTP messages that are much larger than a record, or much smaller.

### Records aren't messages

TLS promises a stream of bytes, like TCP. The records are only packaging. So a client can:

- split a request into many records, even with a few bytes in each
- put several requests into one record
- send a record that has no content at all

{{#language_is_rust}}The last two need some care. `read` gets a buffer with a limited size, so a record may have more data than fits. Keep the rest for the next call.{{/language_is_rust}}{{#language_is_typescript}}The last one needs some care.{{/language_is_typescript}} An empty record isn't the end of the stream, but it looks like it if you return its content to the HTTP server. Read the next record instead.

### The maximum size

A record can have up to 2¹⁴ (16384) bytes of content. The content type and the tag come on top of that.

There's a reason for the limit: the receiver can't use anything from a record until the whole record is there and the tag has been checked. With one huge record, a browser couldn't show the first line of a page before it had downloaded the last one.

So cut larger responses into several records. Each of them is encrypted on its own, with its own number.

### Padding

Encryption hides the content, but not its length. Sometimes that's enough to find out which page somebody is reading.

To hide the length, a client can add any number of zeros **after** the content type:

```
47 45 54 20 2f ... 0d 0a   17   00 00 00 00 00 00
└──────── content ───────┘ type └──── padding ───┘
```

To find the type, start at the end and go back to the last byte that isn't zero.

### Tests

The tester will:

- request up to 100,000 bytes with `GET /bytes/<count>`, and check that no record is too large
- send a request with only a few bytes in each record
- send several requests in one record
- send an empty record, and a request with padding
- upload a large body to `POST /echo`, and expect it back

### Notes

- What if a record has nothing but zeros in it? It has no content type, so it's invalid. Send an `unexpected_message` alert (10).
- Records that are too large deserve an alert as well: `record_overflow` (22). Check the length in the header before you read the body. An encrypted record may have up to 16640 bytes there.
