You have a key exchange, and a function that makes keys. In this stage, you'll put them together, and get the same secrets as the client without ever sending them.

### The transcript

The two hellos weren't protected by anything. Somebody in the middle could have changed them, for example by removing the best cipher suites from the client's list.

That's why every secret in TLS depends on the **transcript**: all handshake messages so far, in order, exactly as they were sent. If somebody changed a single bit, the client and the server have different transcripts. Then they get different keys, and the connection fails.

What goes into the calculations is the SHA-256 hash of the transcript, the **transcript hash**. The transcript contains handshake messages with their 4-byte headers, but **without** the 5-byte record headers.

### The key schedule

This is how the secrets are calculated. `Extract` has the salt on the left and the secret on the right, and `Label` is your HKDF-Expand-Label with an output of 32 bytes:

```
early secret     = Extract(32 zero bytes, 32 zero bytes)

salt             = Label(early secret, "derived", hash of nothing)
handshake secret = Extract(salt, shared secret from X25519)

client handshake traffic secret = Label(handshake secret, "c hs traffic", transcript hash)
server handshake traffic secret = Label(handshake secret, "s hs traffic", transcript hash)
```

- The transcript here is the ClientHello followed by the ServerHello.
- "Hash of nothing" is the SHA-256 hash of zero bytes. It's not an empty context.
- The early secret looks pointless with nothing but zeros in it. It's for clients that already share a secret with the server, for example from an earlier connection. The steps stay the same when there isn't one.

There are two traffic secrets because each direction has its own keys. Otherwise somebody could send your own messages back to you, and they'd look like the client's.

### The key log

Secrets are hard to debug: a wrong one looks as random as the right one. So browsers and TLS libraries can write their secrets to a file, and tools like [Wireshark](https://www.wireshark.org) use it to decrypt recorded connections. If the environment variable `SSLKEYLOGFILE` is set, it's the path of this file.

Each line has a label, the **client's** random (from the ClientHello) and the secret, separated by spaces. The last two are in hexadecimal:

```
CLIENT_HANDSHAKE_TRAFFIC_SECRET 9f1c...e2 5b0a...77
SERVER_HANDSHAKE_TRAFFIC_SECRET 9f1c...e2 c481...0d
```

### Tests

The tester will set `SSLKEYLOGFILE`, connect several times and send a ClientHello. After your ServerHello, it looks for both lines in the file and compares the secrets with its own.

If a secret is wrong, the tester tries common mistakes and tells you if one of them explains your result.

### Notes

- Add lines to the end of the file. Don't overwrite it, because there can be many connections.
- Everybody who can read this file can decrypt the connections. Real servers only write it when somebody asks for it, and so should yours: do nothing if the variable isn't set.
- Keep the transcript up to date: from now on, every handshake message you send or receive goes into it.
{{#language_is_rust}}
- `Hkdf::<Sha256>::extract(Some(salt), input)` returns the extracted secret as the first part of a pair.
{{/language_is_rust}}
