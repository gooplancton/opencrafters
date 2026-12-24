From here on, nobody else can read along. In this stage, you'll send your first encrypted message.

### AES

**AES-128** is a **block cipher**. It scrambles a block of 16 bytes with a 16-byte key, and the same key unscrambles it. Without the key, the result looks random.

Encrypting every block of a message like this would be a mistake, because equal blocks would look equal after the encryption too. So AES is used differently: it encrypts the numbers 1, 2, 3 and so on. That gives a stream of bytes that look random, and the message is XORed with them.

This stream must never repeat. So the counting starts from a **nonce**, a number that's only used once with the same key. If you use a nonce twice, somebody can XOR the two encrypted messages. The streams cancel out, and what's left is one message XORed with the other.

### Authenticated encryption

Encryption alone has a weakness. Somebody who can't read the message can still flip a bit in it, and the same bit flips in the decrypted text.

**GCM** solves this. It also calculates a **tag** of 16 bytes from the key and the encrypted message. When anything was changed, the tag doesn't fit, and the receiver refuses the message. The tag can also cover data that isn't encrypted, the **additional data**. This combination is called **AEAD**: authenticated encryption with associated data.

```
encrypt(key, nonce, additional data, plaintext) -> ciphertext, tag
decrypt(key, nonce, additional data, ciphertext, tag) -> plaintext, or an error
```

### Encrypted records

Each traffic secret from the previous stage gives you a key and an **IV** (initialization vector), with your function from stage 4:

```
key = Label(traffic secret, "key", nothing, 16 bytes)
iv  = Label(traffic secret, "iv", nothing, 12 bytes)
```

To encrypt a record:

1. **Plaintext**: the content, followed by one byte with its real type (22 for a handshake message).
2. **Header**: type **23**, whatever is inside, then `03 03`, then the length of the plaintext **plus 16** for the tag. So an observer can't even see which kind of message it is.
3. **Nonce**: the IV, XORed with the number of the record. The first record you encrypt with a key is number 0, the next one is number 1. Write the number as 12 big-endian bytes for the XOR, so it changes the end of the IV.
4. **Additional data**: the 5 bytes of the header.
5. Send the header, the ciphertext and the tag.

The record number isn't sent. Both sides count. If somebody removes, repeats or reorders records, the nonce is wrong and the decryption fails.

### EncryptedExtensions

Your first encrypted message has the type `8` and answers the extensions that didn't have to be public. You have nothing to say yet, but the message is required. Its body is an empty list with a 2-byte length:

```
08 00 00 02 00 00
```

With the content type that's 7 bytes of plaintext, so the record starts with `17 03 03 00 17` and has 23 more bytes.

### Tests

The tester will read your ServerHello, calculate the keys and decrypt your EncryptedExtensions. If that fails, it tries common mistakes, like a wrong nonce or missing additional data, and tells you what it found.

It's fine to close the connection afterwards.

### Notes

- Encrypt with the **server** traffic secret. The client's secret is for what the client sends.
- Keep the key, the IV and the record number of one direction together. You'll need four of these: two directions, and later a second pair of keys.
- What goes into the transcript is the handshake message itself, not the encrypted record.
{{#language_is_rust}}
- The `aes-gcm` crate has `Aes128Gcm::new_from_slice(&key)`. Its `encrypt` and `decrypt` (from the trait `aead::Aead`) take a nonce and a `Payload { msg, aad }`. The tag is at the end of the encrypted data, which is just where TLS wants it.
{{/language_is_rust}}
{{#language_is_typescript}}
- Use `createCipheriv("aes-128-gcm", key, nonce)` with `setAAD`, `update` and `final`. The tag isn't part of the output: get it with `getAuthTag()` after `final()`, and put it at the end.
{{/language_is_typescript}}
