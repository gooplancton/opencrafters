You have a secure connection. In this stage, you'll finally use it for what you wanted in the first place.

### TLS as a stream

The HTTP server in your starter code doesn't care where its bytes come from. {{#language_is_rust}}It needs something that implements `Read` and `Write`, and gets a `TcpStream` when you run it without a certificate. If your TLS connection implements the same traits, you can pass it to `http::serve` without changing a line of HTTP code.{{/language_is_rust}}{{#language_is_typescript}}It needs a `Stream` with `read` and `write`, and gets a `TcpStream` when you run it without a certificate. If your TLS connection implements the same interface, you can pass it to `serveHttp` without changing a line of HTTP code.{{/language_is_typescript}}

That's what the "S" in HTTPS is: the same HTTP, on top of another stream.

- **Reading** decrypts the next record with the client's application keys, and returns the content.
- **Writing** encrypts the data with your application keys, in a record whose content type is **23** (application data).

### Two pairs of keys

Here's an overview of who uses which keys, and when:

| Keys                   | Used for                                            |
|------------------------|-----------------------------------------------------|
| server handshake keys  | EncryptedExtensions to your Finished                |
| client handshake keys  | the client's Finished                               |
| server application keys| everything you send after your Finished             |
| client application keys| everything the client sends after its Finished      |

### Tests

The tester will send HTTP requests, and check the responses:

```
GET /             -> Hello, world!
GET /echo/hello   -> hello
GET /other.html   -> 404 Not Found
```

It also sends several requests one after the other on the same connection.

In this stage, every request fits into one record.

### Notes

- The nonces depend on the record numbers, so every record counts. If the first response works and the second one doesn't, look at your counters.
- Your server should now work with `openssl s_client -connect localhost:4433 -tls1_3 -quiet`. Type `GET / HTTP/1.1` and press Enter twice.
