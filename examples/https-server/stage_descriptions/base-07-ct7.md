The connection is encrypted now, but the client doesn't know who's at the other end. It could be somebody in the middle, who did a perfect key exchange. In this stage, you'll send your **certificate**.

### Certificates

A certificate is a file that says "this public key belongs to `localhost`". You can't just write one yourself and expect to be believed, so it's signed by a **certificate authority** (CA). Browsers and operating systems come with a list of the CAs they trust.

This public key has nothing to do with the key exchange. That key pair was new and will be forgotten. This one stays the same for months, and the private key that belongs to it is in the file from the `--key` option.

CAs keep their most important key offline, and use it only to sign the certificates of **intermediate** CAs. These sign the certificates for servers. So the client needs a chain that leads to a CA it knows:

```
localhost  ──signed by──▶  intermediate CA  ──signed by──▶  root CA
└──────────── you send these ────────────┘                  the client has this
```

### PEM and DER

The `--cert` file is in the **PEM** format, which is text. It has one block for each certificate, starting with your own:

```
-----BEGIN CERTIFICATE-----
MIIBvTCCAWOgAwIBAgIUQ...
-----END CERTIFICATE-----
```

Between the markers there's base64. Decode it, and you get the certificate in its binary format, **DER**. You don't have to look inside: TLS sends it as it is.

### The Certificate message

It has the type `11`, and is encrypted like the previous message:

| Field           | Format                                                            |
|-----------------|-------------------------------------------------------------------|
| request context | list with a 1-byte length, empty here: `00`                       |
| certificates    | list with a **3-byte** length                                     |

And for each certificate:

| Field      | Format                                                        |
|------------|---------------------------------------------------------------|
| DER data   | list with a 3-byte length                                     |
| extensions | list with a 2-byte length, empty here: `00 00`                |

### Tests

The tester makes new certificates for every run. The `--cert` file has two: one for `localhost`, and the intermediate CA's. Your Certificate message must have both of them, in the order of the file.

It's fine to close the connection afterwards.

### Notes

- This is the second record you encrypt with this key, so its number is 1.
- The certificates are encrypted, unlike in TLS 1.2. An observer can't see them any more.
- To see what's in a certificate, run `openssl x509 -in cert.pem -noout -text`. The tester leaves its files in `$TMPDIR/opencrafters-https-server/`.
{{#language_is_rust}}
- `pem::parse_many` reads all blocks of a file, and `contents()` returns the decoded bytes.
{{/language_is_rust}}
{{#language_is_typescript}}
- A regular expression that finds the text between the markers is enough. `Buffer.from(text, "base64")` ignores the line breaks.
{{/language_is_typescript}}
