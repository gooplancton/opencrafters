Your side of the handshake is done, and the HTTP traffic gets new keys. In this stage, you'll calculate them.

### Why new keys?

The handshake keys were made before anybody had proved anything. They depend only on the two hellos. The new keys depend on the whole handshake, including the certificate and your Finished message.

Using a key for only one purpose is a good habit in general. If one of them leaks, or is used in a wrong way, the damage is limited.

### The rest of the key schedule

It goes on from the handshake secret, with the same steps as before:

```
salt          = Label(handshake secret, "derived", hash of nothing)
master secret = Extract(salt, 32 zero bytes)

client application traffic secret = Label(master secret, "c ap traffic", transcript hash)
server application traffic secret = Label(master secret, "s ap traffic", transcript hash)
```

The transcript now goes from the ClientHello to your own Finished message. The client's Finished message, which you haven't received yet, isn't part of it.

That means you have these keys right after you've sent your Finished. From then on, you encrypt with your new secret: calculate a new key and IV from it, and start counting the records from 0 again.

### Tests

The tester will check your side of the handshake again. Then it looks for two new lines in the key log file:

```
CLIENT_TRAFFIC_SECRET_0 <client random> <secret>
SERVER_TRAFFIC_SECRET_0 <client random> <secret>
```

Write them right after your Finished message, without waiting for the client.

### Notes

- The `0` in the labels is there because both sides can replace these secrets during a long connection. This challenge doesn't need that.
- With these four lines, Wireshark can decrypt a whole connection. In its preferences, look for TLS and "(Pre)-Master-Secret log filename".
