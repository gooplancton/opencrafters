Connections end, and not always because the two sides wanted it. In this stage, you'll make the difference visible.

### Truncation attacks

TCP knows when a connection is closed, but TCP isn't protected. Somebody in the middle can close it at any time. If the client takes this for the normal end, it accepts half a message as a whole one.

"Transfer 100 euros to Ann" and "Transfer 100 euros to Ann, but only if she sends the bike first" start the same way.

So TLS has its own way to say goodbye: the `close_notify` alert (0). It's encrypted like everything else, so nobody can fake it. If the TCP connection ends without one, something's wrong.

The level of this alert is `1` (warning), because it isn't an error:

```
01 00
```

### When to send it

- When your **HTTP server** is done. It returns when the client has asked for the end of the connection with the header `Connection: close`. Send a `close_notify` after the response, and then close the TCP connection.
- When the **client** sends a `close_notify`. For your HTTP server, that's the end of the stream. It returns, and you answer with a `close_notify` too.

### Errors in the middle

A bad record can come at any time, not only during the handshake. Check that you still send the `bad_record_mac` alert when the HTTP server is reading. Don't send a `close_notify` after it: a fatal alert is the last thing you say.

### Tests

The tester will check three connections:

1. It sends a request with `Connection: close`, and expects the response, a `close_notify`, and then the end of the TCP connection.
2. It sends a `close_notify` after a response, and expects the same from you.
3. It sends a request in a record that was changed on the way. It expects a `bad_record_mac` alert and the end of the connection, and no response.

### Notes

{{#language_is_rust}}
- `Read` can only return an `io::Error`, so your alert can't travel through the HTTP server as a value of its own. One way out is to remember the alert in your TLS connection and send it after `http::serve` has returned.
- Return `Ok(0)` from `read` to tell the HTTP server that the stream has ended.
{{/language_is_rust}}
{{#language_is_typescript}}
- Return an empty buffer from `read` to tell the HTTP server that the stream has ended.
- An error that you throw in `read` passes through `serveHttp`, so you can catch it in the same place as errors from the handshake.
{{/language_is_typescript}}
- The client can also send other alerts, for example `user_canceled`. They all mean that the connection is over.
