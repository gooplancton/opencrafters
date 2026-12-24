The key exchange gives you one secret, but a connection needs many keys. In this stage, you'll write the function that makes all of them. It's built from three tools, each on top of the one before.

### Hashes

A **hash function** turns any amount of data into a short fingerprint. You'll use **SHA-256**, whose fingerprints always have 32 bytes:

```
SHA-256("hello")  = 2cf24dba5fb0a30e26e83b2ac5b9e29e...
SHA-256("hellp")  = something completely different
```

- You can't find the data from its hash, except by guessing.
- Nobody has ever found two inputs with the same hash.

So when two hashes are the same, the data is the same.

### HMAC

Anybody can calculate a hash. **HMAC** is a hash that needs a key: only somebody with the key can calculate or check it. It isn't more than two hashes, with the key mixed into both:

```
HMAC(key, data)
```

If you don't know the key, the result looks like 32 random bytes. You'll use this in two ways: to prove that you know a key, and, in this stage, to make new keys.

### HKDF

**HKDF** makes keys out of secrets. It has two halves, and both of them are HMAC:

- **Extract** turns a secret into 32 bytes that look completely random. That's necessary because the result of a key exchange is hard to guess, but not evenly random. It takes a second input, the salt: `Extract(salt, secret) = HMAC(salt, secret)`.
- **Expand** makes a new key from a secret and a description of what it's for, called the info. For up to 32 bytes, it's the start of `HMAC(secret, info + 01)`. (The `01` is a counter, for longer outputs.)

With different descriptions you get keys that have nothing to do with each other. Somebody who finds one of them can't calculate the secret, or any other key.

### HKDF-Expand-Label

TLS has a fixed format for the description. The function **HKDF-Expand-Label** has a secret, a label, a context and a length as inputs, and calls Expand with this info:

| Size | Content                                             |
|------|-----------------------------------------------------|
| 2    | the length of the output                            |
| 1    | the length of the label, including `tls13 `         |
| ...  | `tls13 ` (with a space at the end), and the label   |
| 1    | the length of the context                           |
| ...  | the context                                         |

For the label `key`, an empty context and 16 bytes of output, the info is:

```
00 10  09  74 6c 73 31 33 20 6b 65 79  00
 16     9   t  l  s  1  3     k  e  y   0
```

### Tests

To test this function on its own, add a command to your program. The tester will run it with a secret, a label, a context and a length. The secret and the context are in hexadecimal:

```bash
$ ./your_program.sh expand-label b67b7d690cc16c4e75e54213cb2d37b4e9c912bcded9105d42befd59d391ad38 key '' 16
3fce516009c21727d0f2e4e86ee403bc
```

Print the result in hexadecimal. The secret always has 32 bytes, and the output never has more than 32. The context can be empty, and labels can have spaces in them.

### Notes

- {{#language_is_rust}}`src/main.rs`{{/language_is_rust}}{{#language_is_typescript}}`app/main.ts`{{/language_is_typescript}} has a comment where commands like this one belong.
- You'll call this function with the raw bytes in the next stages, so keep the hexadecimal conversion out of it.
{{#language_is_rust}}
- The `hkdf` crate does the rest: `Hkdf::<Sha256>::from_prk(secret)` and then `expand(&info, &mut output)`. `Sha256` is in the `sha2` crate.
{{/language_is_rust}}
{{#language_is_typescript}}
- `hkdfSync` in Node.js always does Extract and Expand together, so you can't use it here. Use `createHmac("sha256", key)` instead.
{{/language_is_typescript}}
