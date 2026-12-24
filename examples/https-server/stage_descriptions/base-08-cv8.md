Certificates aren't secret: everybody who connects to your server gets a copy, and could send it to somebody else. In this stage, you'll prove that this one is really yours.

### Digital signatures

HMAC proves that you know a key, but whoever checks it has to know the same key. A **digital signature** works with a key pair instead:

```
sign(private key, data)               -> signature
verify(public key, data, signature)   -> yes or no
```

Only you can sign, and everybody can check it. The client has your public key, because it's in your certificate. When your signature fits, you must have the private key.

You'll use **ECDSA** with the curve **P-256** and the hash **SHA-256**. ECDSA doesn't sign the data itself, but its hash. The library does this for you.

### What to sign

If you signed something fixed, somebody could record the signature and send it again. So you sign the transcript hash. It has both random values and both public keys in it, so the signature is only good for this one connection. It also binds your identity to the key exchange: somebody in the middle who does a key exchange of their own has a different transcript.

The signed data has 130 bytes:

| Size | Content                                              |
|------|------------------------------------------------------|
| 64   | spaces (`20`)                                        |
| 33   | the text `TLS 1.3, server CertificateVerify`         |
| 1    | `00`                                                 |
| 32   | the hash of the transcript up to your Certificate    |

The text makes sure that nobody can use this signature for something else, or something else for this signature.

### The CertificateVerify message

It has the type `15`:

| Field     | Format                                                      |
|-----------|-------------------------------------------------------------|
| algorithm | `04 03`, which stands for ecdsa_secp256r1_sha256            |
| signature | list with a 2-byte length                                   |

An ECDSA signature is a pair of numbers. TLS wants them in the **DER** format, which has 70 to 72 bytes most of the time. If yours always have 64 bytes, your library gave you the raw format.

### Tests

The tester will check the signature with the public key from your certificate. The key is in the file from the `--key` option, in the PEM format.

It's fine to close the connection afterwards.

### Notes

- The transcript for this signature ends with the Certificate message. Calculate the hash before you add the CertificateVerify.
- The signature is different every time, even for the same data. ECDSA needs a random number for each signature. Sony once used the same number for all signatures of the PlayStation 3, and people calculated the private key from them. Your library takes care of this.
{{#language_is_rust}}
- Use `p256::ecdsa::SigningKey`. `from_pkcs8_pem` (from the trait `p256::pkcs8::DecodePrivateKey`) reads the key file.
- `sign` (from the trait `p256::ecdsa::signature::Signer`) hashes the data itself. The type you ask for sets the format: `let signature: DerSignature = key.sign(&data);`.
- This library calculates the random number from the key and the data, so your signatures repeat if both are the same. That's safe too.
{{/language_is_rust}}
{{#language_is_typescript}}
- `sign("sha256", data, key)` in `node:crypto` hashes the data and returns the DER format. `createPrivateKey` reads the key file.
{{/language_is_typescript}}
