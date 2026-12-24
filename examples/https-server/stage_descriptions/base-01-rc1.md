Welcome to the HTTPS challenge! Your starter code has a small HTTP server that works. Its only problem is that everybody between you and the client can read and change everything. You'll fix that by putting **TLS 1.3** between HTTP and TCP:

```
 HTTP      GET / HTTP/1.1            you already have this
 TLS       records, encryption       you'll build this
 TCP       a stream of bytes         the operating system does this
```

You'll write the protocol yourself, and use a library for the cryptography. Every stage explains the cryptographic tools it uses: what they do, and what would go wrong without them.

In this stage, you'll read what a client sends, and turn it away politely.

### Records

TLS cuts everything it sends into **records**. A record has a 5-byte header, followed by its content:

| Offset | Size | Field                                          |
|--------|------|------------------------------------------------|
| 0      | 1    | type                                           |
| 1      | 2    | a version number that no longer means anything |
| 3      | 2    | the length of the content                      |
| 5      | ...  | the content                                    |

Numbers in TLS are **big-endian**: the bytes `02 00` are the length 512.

There are four types. You'll see all of them in this challenge:

| Type | Name               | Content                                    |
|------|--------------------|--------------------------------------------|
| 20   | change_cipher_spec | nothing useful, a leftover from the past   |
| 21   | alert              | an error, or the end of the connection     |
| 22   | handshake          | messages that set up the connection        |
| 23   | application data   | everything that's encrypted, HTTP included |

The version is always `03 03` in the records you send. It means TLS 1.2, even though you're building TLS 1.3. Some network equipment used to drop connections with a version it didn't know, so TLS 1.3 disguises itself. Ignore the version in the records you receive.

### Alerts

When something is wrong, TLS doesn't just hang up. It sends an **alert** first, which has two bytes: a level (`2` means fatal) and a description. For example, `70` is `protocol_version`: "I don't speak your version of TLS".

As a whole record, that's:

```
15 03 03 00 02 02 46
│  │     │     │  └─ protocol_version (70)
│  │     │     └─ fatal (2)
│  │     └─ 2 bytes follow
│  └─ version
└─ alert (21)
```

### Tests

The tester will start your server like this:

```bash
$ ./your_program.sh --port 4433 --cert cert.pem --key key.pem
```

You'll need the certificate and the key in a later stage.

Then a client connects that only supports TLS 1.2. It sends one record with its first handshake message, the **ClientHello**. Your server must:

1. Read the whole record.
2. Answer with a fatal `protocol_version` alert.
3. Close the connection.

The tester sends one of the records in small pieces, because TCP doesn't keep the bytes of a record together.

### Notes

- For now, you can answer every client like this. From the next stage on, you'll find out what the client supports.
- Read the whole record before you close the connection. If there are unread bytes, some operating systems throw away what you've just sent.
- To watch a real client get refused, run `openssl s_client -connect localhost:4433 -tls1_2`.
