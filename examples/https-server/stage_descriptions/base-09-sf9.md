You've proved who you are. In this stage, you'll send the last message of your side of the handshake: a checksum that covers everything before it.

### Why another check?

The transcript hash is already in your keys and in your signature. The **Finished** message confirms it once more, with a key that only you and the client have. It proves that you calculated the same secrets, and that nobody changed any message of the handshake, not even the certificates.

### A message authentication code

This is a job for HMAC, which you know from stage 4. Data with an HMAC works like a letter with a seal: anybody can read it, but only somebody with the key can make a seal that fits. This use of HMAC is called a **message authentication code** (MAC).

A signature could do the same job. But a MAC is much faster, and both sides already share a secret.

First, make a key that's only for this purpose. Then calculate the HMAC of the transcript hash:

```
finished key = Label(server handshake traffic secret, "finished", nothing, 32 bytes)
verify data  = HMAC(finished key, transcript hash)
```

The transcript goes up to and includes your CertificateVerify.

### The Finished message

It has the type `20`, and its body is the 32 bytes of verify data. There's no extra length in front of them.

### Tests

The tester will check your whole side of the handshake: ServerHello, EncryptedExtensions, Certificate, CertificateVerify and Finished.

It's fine to close the connection afterwards.

### Notes

- Everything you've sent so far came right after the client's first message. The client can send its request after only one round trip. With TLS 1.2, it took two.
- You can send each message in its own record, or put several into one. The tester accepts both.
{{#language_is_rust}}
- Use `Hmac::<Sha256>` from the `hmac` crate, with the trait `Mac`: `new_from_slice`, `update` and `finalize().into_bytes()`.
{{/language_is_rust}}
