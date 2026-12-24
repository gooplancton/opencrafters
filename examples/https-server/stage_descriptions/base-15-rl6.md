Your server speaks TLS with the tester. In this last stage, you'll make it ready for clients that have never heard of this challenge.

### Which HTTP?

There are several versions of HTTP, and HTTP/2 looks nothing like HTTP/1.1. The client has to know which one to use before it sends its first request. Asking would cost another round trip, so TLS answers the question during the handshake, with an extension called **ALPN** (application-layer protocol negotiation).

The client lists the protocols it supports in extension `16` of its ClientHello. The data is a list with a 2-byte length, and each name in it is a list with a 1-byte length:

```
00 0c  02 68 32  08 68 74 74 70 2f 31 2e 31
       "h2"      "http/1.1"
```

You answer with the same extension in your **EncryptedExtensions**. It has the same format, but only the one name you chose:

```
00 10 00 0b  00 09 08 68 74 74 70 2f 31 2e 31
```

- If the client offers `http/1.1`, choose it, wherever it is in the list.
- If the client sends this extension without `http/1.1` in it, send a fatal `no_application_protocol` alert (120) and close the connection.
- If the client doesn't send this extension at all, don't answer with it either.

### Tests

The tester will first check ALPN with its own client. Then it uses real clients, if it finds them on your computer:

- **OpenSSL**, through Python's `ssl` module
- **curl**

```bash
$ curl --curves X25519 --cacert root.pem https://localhost:4433/
Hello, world!
```

They check everything that a browser checks: the chain of certificates up to the root, the name `localhost`, your signature and both Finished messages.

At the same time, two other connections are stuck in the middle of their handshake. They must not block the rest.

### Try it yourself

The README explains how to make your own certificate. Then open the `https://` URL in your browser. It'll warn you, because no CA that it knows has signed your certificate. After that, look at the details of the connection: there it is, TLS 1.3 with X25519 and AES_128_GCM.

### What's missing?

You've built the core of TLS 1.3, and real clients can't tell the difference. But don't use your server on the internet. A production server also needs more key exchanges and signature algorithms, timeouts for clients that never finish, protection against attacks that nobody in this challenge has tried, and years of review.

### Notes

- You can send the alert before your ServerHello, or encrypted after it.
- If curl reports a `handshake failure`, it may be set up to use other key exchanges. `--curves X25519` makes it send the key you need.
