"""Makes the certificates for the tests: a root, an intermediate and a server certificate."""

import base64
import datetime

from primitives import N, ecdsa_sign, p256_public, sha256


def der(tag, *parts):
    body = b"".join(parts)
    size = len(body)
    if size < 128:
        return bytes([tag, size]) + body
    size = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(size)]) + size + body


def integer(value):
    return der(0x02, value.to_bytes(value.bit_length() // 8 + 1, "big"))


def oid(dotted):
    first, second, *rest = map(int, dotted.split("."))
    out = bytes([first * 40 + second])
    for n in rest:
        digits = [n & 127]
        while n := n >> 7:
            digits.append(n & 127 | 128)
        out += bytes(reversed(digits))
    return der(0x06, out)


def sequence(*parts):
    return der(0x30, *parts)


def signature_der(r, s):
    return sequence(integer(r), integer(s))


def parse_signature(data):
    """Returns (r, s), or None if the data isn't a DER sequence with two integers."""
    if len(data) < 8 or data[0] != 0x30 or data[1] != len(data) - 2:
        return None
    numbers, pos = [], 2
    while pos < len(data):
        if data[pos] != 0x02 or pos + 2 > len(data) or pos + 2 + data[pos + 1] > len(data):
            return None
        numbers.append(int.from_bytes(data[pos + 2:pos + 2 + data[pos + 1]], "big"))
        pos += 2 + data[pos + 1]
    return tuple(numbers) if len(numbers) == 2 else None


def pem(label, data):
    text = base64.b64encode(data).decode()
    lines = [text[i:i + 64] for i in range(0, len(text), 64)]
    return "\n".join([f"-----BEGIN {label}-----", *lines, f"-----END {label}-----", ""])


ECDSA_SHA256 = sequence(oid("1.2.840.10045.4.3.2"))
P256_KEY = sequence(oid("1.2.840.10045.2.1"), oid("1.2.840.10045.3.1.7"))


class Certificate:
    def __init__(self, rng, name, issuer=None, dns_name=None):
        self.key = rng.randrange(1, N)
        self.public = p256_public(self.key)
        self.point = b"\x04" + b"".join(c.to_bytes(32, "big") for c in self.public)
        self.name = sequence(der(0x31, sequence(oid("2.5.4.3"), der(0x0C, name.encode()))))
        self.key_id = sha256(self.point)[:20]
        issuer = issuer or self
        is_ca = dns_name is None
        now = datetime.datetime.now(datetime.timezone.utc)
        times = [der(0x17, (now + datetime.timedelta(days=d)).strftime("%y%m%d%H%M%SZ").encode()) for d in (-1, 30)]
        extension = lambda number, critical, *value: sequence(  # noqa: E731
            oid(f"2.5.29.{number}"), der(0x01, b"\xff") if critical else b"", der(0x04, *value))
        extensions = [
            extension(14, False, der(0x04, self.key_id)),
            extension(35, False, sequence(der(0x80, issuer.key_id))),
            extension(19, True, sequence(der(0x01, b"\xff")) if is_ca else sequence()),
            # Key usage: signing certificates for a CA, digital signatures for a server
            extension(15, True, der(0x03, b"\x01\x06" if is_ca else b"\x07\x80")),
        ]
        if not is_ca:
            extensions.append(extension(37, False, sequence(oid("1.3.6.1.5.5.7.3.1"))))  # for TLS servers
            extensions.append(extension(17, False, sequence(der(0x82, dns_name.encode()), der(0x87, bytes([127, 0, 0, 1])))))
        body = sequence(
            der(0xA0, integer(2)), integer(rng.getrandbits(120) | 1), ECDSA_SHA256, issuer.name, sequence(*times), self.name,
            sequence(P256_KEY, der(0x03, b"\0", self.point)), der(0xA3, sequence(*extensions)))
        signature = signature_der(*ecdsa_sign(issuer.key, body, rng))
        self.der = sequence(body, ECDSA_SHA256, der(0x03, b"\0", signature))
        self.pem = pem("CERTIFICATE", self.der)

    def key_pem(self):
        private = sequence(integer(1), der(0x04, self.key.to_bytes(32, "big")), der(0xA1, der(0x03, b"\0", self.point)))
        return pem("PRIVATE KEY", sequence(integer(0), P256_KEY, der(0x04, private)))
