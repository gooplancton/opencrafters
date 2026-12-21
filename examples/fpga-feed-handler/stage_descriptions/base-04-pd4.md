In this stage, you'll handle short packets correctly.

### Ethernet padding

Ethernet frames are at least 60 bytes long (64 with the checksum, which the MAC removes). With 42 bytes of headers, any UDP payload shorter than 18 bytes is followed by **padding**: zeros that aren't part of the payload. Your filter currently forwards them as data.

The UDP length field tells you how long the payload really is: `udp_len - 8` bytes. Forward exactly that many bytes, and put `out_last` on the last of them, not on the frame's last byte.

```
offset   42  43  44  45  46 ... 59
byte     a1  b2  c3  00  00 ... 00     udp_len = 11  →  payload = a1 b2 c3
out      a1  b2  c3(last)
```

### Tests

The tester sends packets with payloads from 1 byte up, and checks that no padding leaks through.
