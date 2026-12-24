You know what the client wants. In this stage, you'll answer with a **ServerHello**, which has your half of a key exchange in it.

### The problem: agreeing on a secret in public

To encrypt anything, you and the client need a secret that nobody else knows. But you've never met, and everybody on the network can read your messages. How can you agree on a secret?

### Key exchange

The answer is called **Diffie-Hellman**. Here it is with small numbers. Both sides use the public numbers 5 and 23:

| Step                              | Client                    | Server                      |
|-----------------------------------|---------------------------|-----------------------------|
| Choose a random **private key**   | 6                         | 15                          |
| Calculate the **public key**      | 5⁶ mod 23 = **8**         | 5¹⁵ mod 23 = **19**         |
| Send the public key               | 8 →                       | ← 19                        |
| Combine it with your private key  | 19⁶ mod 23 = **2**        | 8¹⁵ mod 23 = **2**          |

Both sides get 2, because (5¹⁵)⁶ and (5⁶)¹⁵ are the same. Somebody who listens sees 5, 23, 8 and 19. To find the secret, they'd have to find out which power of 5 gives 8. With numbers this small you can try them all. With large ones, nobody knows a way that's fast enough.

**X25519** does the same with points on an elliptic curve instead of powers. Private keys, public keys and the shared secret all have 32 bytes. Your library does the math.

Make a **new** key pair for every connection, and forget the private key afterwards. If somebody steals your server's files next year, they still can't decrypt the connections they recorded today. This is called **forward secrecy**.

The client already sent its public key in the ClientHello, before it knew whether you'd support X25519. It guessed right, and saved a round trip.

### The ServerHello

It's a handshake message with type `2`, in a record with type 22:

| Field              | Content                                                              |
|--------------------|----------------------------------------------------------------------|
| legacy version     | `03 03`                                                              |
| random             | 32 random bytes                                                      |
| session ID         | the client's session ID, with its 1-byte length                      |
| cipher suite       | `13 01`                                                              |
| compression method | `00`                                                                 |
| extensions         | list with a 2-byte length                                            |

It has two extensions. They look a bit different here than in the ClientHello, because the server chooses one value instead of listing several:

```
00 2b 00 02 03 04                       supported_versions: TLS 1.3
00 33 00 24 00 1d 00 20 <32 bytes>      key_share: X25519, and your public key
```

With a 32-byte session ID, the record starts with `16 03 03 00 7a 02 00 00 76`.

### Tests

The tester will connect several times and check every field of your ServerHello. The random and the public key must be different every time. The session ID can be empty.

It's fine to close the connection after the ServerHello.

### Notes

- Echo the session ID exactly. It does nothing in TLS 1.3, but it makes the handshake look like TLS 1.2 to old network equipment.
- Random numbers in cryptography must be impossible to predict. Use the operating system's generator, never something like `Math.random()`.
- You'll build many of these messages. A function that puts the length in front of some bytes makes them easier to write.
{{#language_is_rust}}
- Use the `x25519-dalek` crate: `EphemeralSecret::random_from_rng(OsRng)`, `PublicKey::from(&secret)` and `secret.diffie_hellman(&client_key)`. `OsRng` is in the `rand_core` crate, and also has `fill_bytes` for the random.
{{/language_is_rust}}
{{#language_is_typescript}}
- Everything is in `node:crypto`: `randomBytes`, `generateKeyPairSync("x25519")` and `diffieHellman({ privateKey, publicKey })`.
- Node.js works with key objects. To get the 32 raw bytes of a public key, export it as a JWK: `publicKey.export({ format: "jwk" }).x` is the key in base64url. For the opposite direction, pass `{ key: { kty: "OKP", crv: "X25519", x }, format: "jwk" }` to `createPublicKey`.
{{/language_is_typescript}}
