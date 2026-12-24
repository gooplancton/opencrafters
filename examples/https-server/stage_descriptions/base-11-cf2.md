So far, you've only sent encrypted records. In this stage, you'll decrypt one, and check that the client got the same keys and the same transcript as you.

### Decrypting a record

It's the reverse of what you did in stage 6. Use the key and IV from the **client** handshake traffic secret, and count the client's records from 0:

1. Read the header and the body. The last 16 bytes of the body are the tag.
2. Decrypt. The additional data is the 5-byte header, as you received it.
3. The last byte of the plaintext is the real type of the content.

If the tag doesn't fit, somebody changed the record, or it was encrypted with another key. Then don't look at the plaintext at all: send a `bad_record_mac` alert (20), and close the connection.

### change_cipher_spec

Before its Finished message, the client may send this record:

```
14 03 03 00 01 01
```

It's a leftover from TLS 1.2 that makes the connection look familiar to old network equipment. It isn't encrypted and doesn't mean anything. Skip it, and don't count it.

### The client's Finished

It works like yours, with two differences: the finished key comes from the **client** handshake traffic secret, and the transcript includes your own Finished message.

Calculate what the verify data should be, and compare it with what the client sent. If it's different, send a `decrypt_error` alert (51) and close the connection.

### Comparing secrets

A normal comparison stops at the first byte that's different. So it takes a tiny bit longer when the first bytes are right. An attacker who measures this can find a valid value byte by byte. This is a **timing attack**, and it has worked against real servers.

Compare MACs with a function that always takes the same time.

### Which key for the alerts?

You've already sent your Finished message, so everything you send now is encrypted with your **application** traffic secret, alerts included. The plaintext of an alert record is the two bytes of the alert and the content type `21`.

### Tests

The tester will finish the handshake in several ways:

- With a correct Finished message, sometimes after a change_cipher_spec record. You must not send an alert.
- With wrong verify data. It expects an encrypted `decrypt_error` alert.
- With a record that was changed on the way. It expects an encrypted `bad_record_mac` alert.

The connection must be closed after an alert.

### Notes

- The handshake is now complete. From here on, the client encrypts with its application traffic secret. Switch the keys, and start counting from 0.
- If a client doesn't like your certificate, it sends an alert instead of a Finished message. Just close the connection then.
{{#language_is_rust}}
- `verify_slice` from the trait `Mac` compares in constant time.
{{/language_is_rust}}
{{#language_is_typescript}}
- Use `createDecipheriv` with `setAAD` and `setAuthTag`. If the tag is wrong, `final()` throws an error. `update()` already returns the plaintext before that, so don't use it until `final()` was successful.
- `timingSafeEqual` compares in constant time. Both buffers must have the same length, so check that first.
{{/language_is_typescript}}
