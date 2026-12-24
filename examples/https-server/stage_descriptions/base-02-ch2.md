The client's first message says what it can do. In this stage, you'll read it, and refuse clients that you have nothing in common with.

### Handshake messages

A record with type 22 contains a handshake message, which has its own 4-byte header:

| Size | Field                                         |
|------|-----------------------------------------------|
| 1    | message type (`1` for the ClientHello)        |
| 3    | length of the rest of the message (3 bytes!)  |

### The ClientHello

These fields follow. A "list" starts with its own length in bytes, and the table says how many bytes that length takes up:

| Field               | Format                                                                   |
|---------------------|--------------------------------------------------------------------------|
| legacy version      | 2 bytes, always `03 03`                                                  |
| random              | 32 random bytes                                                          |
| session ID          | list with a 1-byte length                                                |
| cipher suites       | list with a 2-byte length, 2 bytes per cipher suite                      |
| compression methods | list with a 1-byte length                                                |
| extensions          | list with a 2-byte length                                                |

Each extension is a 2-byte number, followed by its data as a list with a 2-byte length. They come in any order, and most of them don't concern you.

### What you're looking for

TLS lets both sides choose their cryptography. You'll only support one choice for each part. Every modern client supports the version and the cipher suite, and almost all of them support X25519.

| What         | Your choice                       | Where the client lists it                |
|--------------|-----------------------------------|------------------------------------------|
| Version      | TLS 1.3 (`03 04`)                 | extension 43, `supported_versions`       |
| Cipher suite | TLS_AES_128_GCM_SHA256 (`13 01`)  | the cipher suites                        |
| Key exchange | X25519 (`00 1d`)                  | extension 51, `key_share`                |

You'll find out what these names mean when you use them. A **cipher suite** is a set of tools: here it's AES-128-GCM for encryption, and SHA-256 for hashing.

- The data of `supported_versions` is a list with a 1-byte length, with 2 bytes per version.
- The data of `key_share` is a list with a 2-byte length. Every entry is a 2-byte group (the kind of key exchange), followed by a public key as a list with a 2-byte length. An X25519 key has 32 bytes. Keep it: you'll need it in the next stage.

### Refusing clients

Send a fatal alert and close the connection in these cases:

| Problem                                                                 | Alert                    |
|-------------------------------------------------------------------------|--------------------------|
| `supported_versions` is missing, or TLS 1.3 isn't in it                 | `protocol_version` (70)  |
| the client doesn't support your cipher suite                            | `handshake_failure` (40) |
| there's no X25519 key in `key_share`                                    | `handshake_failure` (40) |
| a length says that there are more bytes than there really are           | `decode_error` (50)      |

The last one is about security. The ClientHello comes from a stranger, and so do all the lengths in it. **Heartbleed**, one of the worst bugs in the history of TLS, was a server that believed a length sent by the client, and answered with the contents of its own memory.

### Tests

The tester will connect with several clients. Some of them must be refused with the right alert. The others offer everything you need: you don't have an answer for them yet, so close the connection or keep it open, but don't send an alert.

The clients also list versions, groups and extensions that don't exist. Real browsers do that too, to make sure that servers ignore what they don't know.

### Notes

- Write a small reader with functions like "read a number with 2 bytes" and "read a list with a 2-byte length". Check the bounds there, and you can't forget it anywhere else.
- Don't search the message for the bytes `03 04`. They can be part of a random number.
- A client may support X25519 without sending a key for it. The standard says that you should then ask for one, with a message called HelloRetryRequest. It's rare, so this challenge skips it.
- The format is defined in [RFC 8446, section 4.1.2](https://www.rfc-editor.org/rfc/rfc8446#section-4.1.2).
