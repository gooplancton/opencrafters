In this stage, you'll decode **every** message in a packet.

### Multiple messages

To save bandwidth, feeds pack several messages into one packet, back to back, with nothing between them. After decoding a message, if there are bytes left in the packet, the next message starts right there with its own presence map.

### Reusing the template identifier

Consecutive messages often use the same template. Remember the first PMAP bit: when it's **0**, the template identifier isn't in the stream and the message uses the **same template as the previous message**. This is your first FAST **operator** (the template identifier uses the *copy* operator, which you'll implement for regular fields later).

The previous template identifier only carries over within a packet: the first message of a packet always includes it.

### Tests

The tester will run `decode` on packets holding up to four messages:

```bash
$ ./your_program.sh decode templates.xml capture.pcap
#1.1 template=12 34=48001|270=4501.25
#1.2 template=12 34=48002|270=4501.5
#1.3 template=350 34=48003|75=20250117
#2.1 template=12 34=48004|270=4502
```

The second number in `#1.2` is the message's position within its packet.

### Notes

- Keep decoding until you've consumed exactly all the bytes of the packet.
