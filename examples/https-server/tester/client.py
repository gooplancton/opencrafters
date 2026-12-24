"""A TLS 1.3 client that knows what the server should do, and says what went wrong when it doesn't.

It has the client's private key, so it can compute every secret the server
should have. When a secret or a record is wrong, it tries the usual mistakes to
find out which one was made.
"""

import itertools
import socket
import struct

import x509
from primitives import AesGcm, ecdsa_verify, expand_label, hkdf_extract, hmac256, sha256, x25519, x25519_public
from report import TestFailed, compare, hexdump

TIMEOUT = 5
CHANGE_CIPHER_SPEC, ALERT, HANDSHAKE, APPLICATION_DATA = 20, 21, 22, 23
RECORD_TYPES = {20: "change_cipher_spec", 21: "alert", 22: "handshake", 23: "application_data"}
MESSAGES = {1: "ClientHello", 2: "ServerHello", 4: "NewSessionTicket", 8: "EncryptedExtensions", 11: "Certificate",
            13: "CertificateRequest", 15: "CertificateVerify", 20: "Finished", 24: "KeyUpdate"}
ALERTS = {0: "close_notify", 10: "unexpected_message", 20: "bad_record_mac", 22: "record_overflow", 40: "handshake_failure",
          42: "bad_certificate", 47: "illegal_parameter", 50: "decode_error", 51: "decrypt_error", 70: "protocol_version",
          80: "internal_error", 109: "missing_extension", 110: "unsupported_extension", 120: "no_application_protocol"}
SERVER_NAME, GROUPS, SIGNATURES, ALPN, VERSIONS, PSK_MODES, KEY_SHARE = 0, 10, 13, 16, 43, 45, 51
AES_128_GCM_SHA256, X25519, P256, X25519_MLKEM768, ECDSA_P256_SHA256 = 0x1301, 29, 23, 0x11EC, 0x0403
HELLO_RETRY_RANDOM = sha256(b"HelloRetryRequest")
ZEROS = bytes(32)
EMPTY_HASH = sha256(b"")


def u16(n):
    return n.to_bytes(2, "big")


def vec(size, *parts):
    """A list with its length in front, in `size` bytes."""
    data = b"".join(parts)
    return len(data).to_bytes(size, "big") + data


def alert_name(code):
    return f"{ALERTS.get(code, 'unknown')} ({code})"


def handshake_message(kind, body):
    return bytes([kind]) + vec(3, body)


class Hello:
    """A ClientHello with random contents."""

    def __init__(self, rng, versions=(0x0304, 0x0303), ciphers=(0x1301, 0x1302, 0x1303), shares=(X25519,), groups=(X25519, P256),
                 alpn=None, session_id=None, post_quantum=False, broken=None):
        self.private = rng.randbytes(32)
        self.public = x25519_public(self.private)
        self.random = rng.randbytes(32)
        self.session_id = rng.randbytes(32) if session_id is None else session_id
        self.alpn = alpn
        grease = lambda: rng.randrange(16) * 0x1010 + 0x0A0A  # noqa: E731 - values that no server knows, to test that it ignores them
        entries = []
        for group in shares:
            key = {X25519: lambda: self.public, P256: lambda: b"\x04" + rng.randbytes(64)}[group]()
            entries.append(u16(group) + vec(2, key))
        if post_quantum:
            entries.insert(0, u16(X25519_MLKEM768) + vec(2, rng.randbytes(1216)))
            groups = (X25519_MLKEM768, *groups)
        unknown = grease()
        extensions = [
            (SERVER_NAME, vec(2, b"\0", vec(2, b"localhost"))),
            (GROUPS, vec(2, u16(unknown), *map(u16, groups))),
            (SIGNATURES, vec(2, *map(u16, (0x0403, 0x0804, 0x0401, 0x0503)))),
            (PSK_MODES, vec(1, b"\x01")),
            (KEY_SHARE, vec(2, u16(unknown) + vec(2, b"\0"), *entries)),
            (11, vec(1, b"\0")),
            (23, b""),
            (grease(), rng.randbytes(rng.randrange(8))),
        ]
        if versions is not None:
            extensions.append((VERSIONS, vec(1, u16(grease()), *map(u16, versions))))
        if alpn:
            extensions.append((ALPN, vec(2, *(vec(1, name.encode()) for name in alpn))))
        rng.shuffle(extensions)
        encoded = [u16(kind) + vec(2, body) for kind, body in extensions]
        suites = vec(2, u16(grease()), *map(u16, ciphers))
        if broken == "extension":
            kind, body = extensions[-1]
            encoded[-1] = u16(kind) + u16(len(body) + rng.randint(1, 200)) + body
        if broken == "ciphers":
            suites = u16(40000) + suites[2:]
        self.message = handshake_message(1, u16(0x0303) + self.random + vec(1, self.session_id) + suites + b"\x01\0" + vec(2, *encoded))


class Keys:
    """The keys for one direction, with the number of the next record."""

    def __init__(self, secret):
        self.secret, self.seq = secret, 0
        self.key, self.iv = expand_label(secret, "key", b"", 16), expand_label(secret, "iv", b"", 12)
        self.aead = AesGcm(self.key)

    def nonce(self, seq):
        return (int.from_bytes(self.iv, "big") ^ seq).to_bytes(12, "big")

    def seal(self, kind, data, padding=0, tamper=False):
        plaintext = data + bytes([kind]) + bytes(padding)
        header = bytes([APPLICATION_DATA, 3, 3]) + u16(len(plaintext) + 16)
        sealed = bytearray(self.aead.seal(self.nonce(self.seq), plaintext, header))
        if tamper:
            sealed[0] ^= 1
        self.seq += 1
        return header + bytes(sealed)


class Client:
    def __init__(self, h, hello, fragment=False):
        self.h, self.log, self.rng, self.hello = h, h.log, h.rng, hello
        self.sock = socket.create_connection(("127.0.0.1", h.port), timeout=TIMEOUT)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.fragment = fragment
        self.transcript = [("ClientHello", hello.message)]
        self.messages = b""  # decrypted handshake messages that haven't been handled yet
        self.reading = self.writing = None
        self.http = b""
        self.pushed_back = None
        extra = " in small TCP segments" if fragment else ""
        self.log.plain(f"-> ClientHello ({len(hello.message)} bytes{extra})")
        self.send(bytes([HANDSHAKE, 3, 1]) + vec(2, hello.message))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.sock.close()

    # ------------------------------------------------------------------ records

    def send(self, data):
        try:
            if not self.fragment:
                return self.sock.sendall(data)
            pos = 0
            while pos < len(data):
                size = self.rng.choice((1, 3, 4, 50, 400)) if pos else 3  # the first cut is inside the record header
                self.sock.sendall(data[pos:pos + size])
                pos += size
                self.h.pause(0.004)
        except OSError:
            pass  # the server closed the connection: what it sent before says more than this error

    def _receive(self, size):
        data = b""
        while len(data) < size:
            try:
                chunk = self.sock.recv(size - len(data))
            except ConnectionError:
                chunk = b""
            if not chunk:
                break
            data += chunk
        return data

    def record(self, expecting, timeout=TIMEOUT):
        """Returns the next record as (type, header, body), or None when the server closed the connection."""
        if self.pushed_back:
            record, self.pushed_back = self.pushed_back, None
            return record
        self.sock.settimeout(timeout)
        try:
            header = self._receive(5)
            if not header:
                return None
            if header.startswith(b"HTTP"):
                raise TestFailed(f"Expected {expecting}, but your server answered in plain HTTP")
            if header[0] not in RECORD_TYPES:
                raise TestFailed(f"Expected a TLS record with {expecting}, but {header[0]} (0x{header[0]:02x}) isn't a record type",
                                 "The record starts with:\n" + hexdump(header))
            if len(header) < 5:
                raise TestFailed(f"Expected {expecting}, but your server closed the connection inside a record header")
            size = int.from_bytes(header[3:], "big")
            if header[1:3] != b"\x03\x03":
                raise TestFailed(f"The version in the record header must be 03 03, got {header[1:3].hex(' ')}", hexdump(header))
            if size > (16640 if header[0] == APPLICATION_DATA else 16384):
                raise TestFailed(f"The record is too large: its header says {size} bytes, but the limit is 16384 bytes of data "
                                 "(plus the content type and the tag if it's encrypted)", hexdump(header))
            body = self._receive(size)
            if len(body) < size:
                raise TestFailed(f"The record header says that {size} bytes follow, but your server closed the connection after {len(body)}",
                                 hexdump(header + body))
            return header[0], header, body
        except socket.timeout:
            raise TimeoutError from None

    def need(self, expecting):
        """Like record(), but the server has to send one. Skips change_cipher_spec, which servers may send."""
        try:
            while True:
                record = self.record(expecting)
                if record is None:
                    self.h.pause(0.1)
                    self.h.check_alive()  # a crash explains it better
                    raise TestFailed(f"Expected {expecting}, but your server closed the connection")
                if record[0] != CHANGE_CIPHER_SPEC:
                    return record
        except TimeoutError:
            raise TestFailed(f"Expected {expecting}, but received nothing within {TIMEOUT} seconds") from None

    def decrypt(self, record, expecting):
        """Returns (content type, content) of an encrypted record."""
        kind, header, body = record
        if kind == ALERT:
            raise TestFailed(f"Expected {expecting}, but your server sent the alert {alert_name(body[-1] if body else -1)}")
        if kind != APPLICATION_DATA:
            raise TestFailed(f"Expected {expecting} in an encrypted record with type 23, got a record with type {kind} ({RECORD_TYPES[kind]}). "
                             "Everything after the ServerHello is encrypted.", hexdump(header + body))
        plaintext = self.reading.aead.open(self.reading.nonce(self.reading.seq), body, header)
        if plaintext is None:
            raise TestFailed(f"Couldn't decrypt the record with {expecting}: the authentication tag is wrong", self.why_undecryptable(header, body))
        self.reading.seq += 1
        content = plaintext.rstrip(b"\0")
        if not content or content[-1] not in (ALERT, HANDSHAKE, APPLICATION_DATA):
            raise TestFailed("The record was decrypted, but its plaintext doesn't end with a content type (21, 22 or 23)",
                             "The plaintext:\n" + hexdump(plaintext))
        if len(content) - 1 > 16384:
            raise TestFailed(f"The record is too large: it holds {len(content) - 1} bytes, but the limit is 16384")
        return content[-1], content[:-1]

    def expect_alert(self, code, why, close=True):
        """Waits for a fatal alert, encrypted if the handshake has got that far."""
        expecting = f"the alert {alert_name(code)}"
        kind, header, body = record = self.need(expecting)
        if self.reading and kind == APPLICATION_DATA:
            kind, body = self.decrypt(record, expecting)
        elif self.reading and self.reading is not getattr(self, "server_handshake", None) and kind == ALERT:
            raise TestFailed(f"Expected {expecting} in an encrypted record, but it wasn't encrypted")
        if kind != ALERT:
            raise TestFailed(f"Expected {expecting} ({why}), got a record with type {kind} ({RECORD_TYPES[kind]})", hexdump(header + body))
        if len(body) != 2:
            raise TestFailed(f"An alert has 2 bytes, got {len(body)}", hexdump(body))
        if body[1] != code:
            raise TestFailed(f"Expected {expecting} ({why}), got {alert_name(body[1])}")
        if code and body[0] != 2:
            raise TestFailed(f"The level of this alert must be fatal (2), got {body[0]}")
        self.log.success(f"✓ Received the alert {alert_name(code)}")
        if close:
            self.expect_close()

    def expect_close(self):
        try:
            record = self.record("the end of the connection")
        except TimeoutError:
            raise TestFailed(f"Your server should close the TCP connection after the alert, but it was still open after {TIMEOUT} seconds") from None
        if record is not None:
            raise TestFailed("Your server should close the TCP connection after the alert, but it sent another record", hexdump(record[1] + record[2]))

    def expect_no_alert(self, wait=0.4):
        """The server may close the connection, wait or go on, as long as it doesn't refuse."""
        try:
            record = self.record("no alert", wait)
        except TimeoutError:
            return
        if record and record[0] == ALERT:
            raise TestFailed(f"Your server refused a client that did nothing wrong, with the alert {alert_name(record[2][-1] if record[2] else -1)}")
        if record and record[0] == APPLICATION_DATA and self.reading:
            kind, content = self.decrypt(record, "no alert")
            if kind == ALERT:
                raise TestFailed(f"Your server refused a client that did nothing wrong, with the alert {alert_name(content[-1])}")

    # ---------------------------------------------------------------- handshake

    def data(self):
        return b"".join(message for _, message in self.transcript)

    def server_hello(self):
        kind, header, body = self.need("a ServerHello")
        if kind == ALERT:
            raise TestFailed(f"Expected a ServerHello, but your server sent the alert {alert_name(body[-1] if body else -1)}")
        if kind != HANDSHAKE:
            raise TestFailed(f"Expected a ServerHello in a record with type 22, got type {kind} ({RECORD_TYPES[kind]})", hexdump(header + body))
        dump = "The record:\n" + hexdump(header + body, 160)
        if not body or body[0] != 2:
            raise TestFailed(f"Expected a ServerHello (message type 2), got message type {body[0] if body else 'nothing'}", dump)
        if int.from_bytes(body[1:4], "big") != len(body) - 4:
            raise TestFailed(f"The message header says that {int.from_bytes(body[1:4], 'big')} bytes follow, but there are {len(body) - 4}", dump)
        pos = 4

        def take(size, what):
            nonlocal pos
            if pos + size > len(body):
                raise TestFailed(f"The ServerHello ends in the middle of {what} (at offset {pos})", dump)
            pos += size
            return body[pos - size:pos]

        def expect(size, want, what):
            got = take(size, what)
            if got != want:
                raise TestFailed(f"Wrong {what} in the ServerHello (at offset {pos - size})", compare(want, got) + "\n" + dump)

        expect(2, b"\x03\x03", "legacy_version")
        self.server_random = take(32, "the random")
        if self.server_random == HELLO_RETRY_RANDOM:
            raise TestFailed("Your server sent a HelloRetryRequest, but the client had everything you need", dump)
        if self.server_random == ZEROS or self.server_random == self.hello.random:
            raise TestFailed("The random in the ServerHello must be 32 new random bytes", dump)
        expect(1, bytes([len(self.hello.session_id)]), "session ID length")
        expect(len(self.hello.session_id), self.hello.session_id, "session ID (it must be the client's)")
        expect(2, u16(AES_128_GCM_SHA256), "cipher suite")
        expect(1, b"\0", "compression method")
        end = int.from_bytes(take(2, "the length of the extensions"), "big") + pos
        if end != len(body):
            raise TestFailed(f"The extensions should be {len(body) - pos} bytes long according to the message header, but their own length says {end - pos}", dump)
        extensions = {}
        while pos < end:
            number = int.from_bytes(take(2, "an extension"), "big")
            extensions[number] = take(int.from_bytes(take(2, "an extension"), "big"), f"extension {number}")
        for number, name in ((VERSIONS, "supported_versions"), (KEY_SHARE, "key_share")):
            if number not in extensions:
                raise TestFailed(f"The ServerHello has no {name} extension ({number})", dump)
        for number in extensions:
            if number not in (VERSIONS, KEY_SHARE):
                raise TestFailed(f"Extension {number} doesn't belong in the ServerHello", dump)
        if extensions[VERSIONS] != b"\x03\x04":
            raise TestFailed("The supported_versions extension must hold the chosen version", compare(b"\x03\x04", extensions[VERSIONS]) + "\n" + dump)
        share = extensions[KEY_SHARE]
        if len(share) != 36 or share[:4] != u16(X25519) + u16(32):
            raise TestFailed("The key_share extension must hold the group (00 1d), the length of the key (00 20) and your public key (32 bytes)",
                             "Received: " + share.hex(" "))
        self.server_public = share[4:]
        if self.server_public in (self.hello.public, ZEROS):
            raise TestFailed("The public key in the key_share extension must be your own" + (", not the client's" if any(self.server_public) else ""), dump)
        self.transcript.append(("ServerHello", body))
        self.shared = x25519(self.hello.private, self.server_public)
        self.early = hkdf_extract(ZEROS, ZEROS)
        self.handshake = hkdf_extract(expand_label(self.early, "derived", EMPTY_HASH, 32), self.shared)
        self.master = hkdf_extract(expand_label(self.handshake, "derived", EMPTY_HASH, 32), ZEROS)
        th = sha256(self.data())
        self.client_handshake = Keys(expand_label(self.handshake, "c hs traffic", th, 32))
        self.server_handshake = Keys(expand_label(self.handshake, "s hs traffic", th, 32))
        self.reading, self.writing = self.server_handshake, self.client_handshake

    def message(self, kind):
        """Returns the body of the next handshake message, which must have the given type."""
        expecting = {8: "the EncryptedExtensions", 11: "the Certificate", 15: "the CertificateVerify", 20: "the Finished message"}[kind]
        while len(self.messages) < 4 or len(self.messages) < 4 + int.from_bytes(self.messages[1:4], "big"):
            try:
                content_type, content = self.decrypt(self.need(expecting), expecting)
            except TestFailed as e:
                if self.messages:
                    e.details += (f"\nBefore that, your server sent {len(self.messages)} bytes of a handshake message whose header "
                                  f"says that it has {int.from_bytes(self.messages[1:4], 'big')} bytes:\n{hexdump(self.messages)}")
                raise
            if content_type == ALERT:
                raise TestFailed(f"Expected {expecting}, but your server sent the alert {alert_name(content[-1] if content else -1)}")
            if content_type != HANDSHAKE:
                raise TestFailed(f"Expected {expecting} with the content type 22 (handshake), got content type {content_type}", hexdump(content))
            self.messages += content
        size = 4 + int.from_bytes(self.messages[1:4], "big")
        message, self.messages = self.messages[:size], self.messages[size:]
        if message[0] != kind:
            raise TestFailed(f"Expected {expecting} (message type {kind}), got message type {message[0]} ({MESSAGES.get(message[0], 'unknown')})", hexdump(message))
        self.transcript.append((MESSAGES[kind], message))
        return message[4:]

    def encrypted_extensions(self, alpn=None):
        body = self.message(8)
        dump = "The message (without its header):\n" + hexdump(body)
        if len(body) < 2 or int.from_bytes(body[:2], "big") != len(body) - 2:
            raise TestFailed("The EncryptedExtensions must hold the length of the extensions (2 bytes) and then the extensions", dump)
        pos, extensions = 2, {}
        while pos < len(body):
            number, size = int.from_bytes(body[pos:pos + 2], "big"), int.from_bytes(body[pos + 2:pos + 4], "big")
            if pos + 4 + size > len(body):
                raise TestFailed(f"Extension {number} ends after the end of the message", dump)
            extensions[number] = body[pos + 4:pos + 4 + size]
            pos += 4 + size
        for number in extensions:
            if number not in (SERVER_NAME, GROUPS) and not (number == ALPN and self.hello.alpn):
                raise TestFailed(f"Extension {number} doesn't belong in the EncryptedExtensions"
                                 + (" (the client didn't ask for it)" if number == ALPN else ""), dump)
        if alpn:
            want = vec(2, vec(1, alpn.encode()))
            if ALPN not in extensions:
                raise TestFailed(f"The client offered {', '.join(self.hello.alpn)}, but the EncryptedExtensions have no ALPN extension (16)", dump)
            if extensions[ALPN] != want:
                raise TestFailed(f"The ALPN extension must hold a list with only {alpn}", compare(want, extensions[ALPN]))

    def certificate(self, chain):
        body = self.message(11)
        dump = "The message starts with (without its header):\n" + hexdump(body)
        if b"-----BEGIN" in body:
            raise TestFailed("The Certificate message must hold the certificates in DER format, but it has PEM text in it", dump)
        want = b"\0" + vec(3, *(vec(3, cert.der) + b"\0\0" for cert in chain))
        if body != want:
            if body == b"\0" + vec(3, *(vec(3, cert.der) for cert in chain)):
                why = "Every certificate must be followed by the length of its extensions (00 00)"
            elif body == b"\0" + vec(3, vec(3, chain[0].der) + b"\0\0"):
                why = "Only the first certificate of the file was sent. The client needs all of them"
            elif body == b"\0" + vec(3, *(vec(3, cert.der) + b"\0\0" for cert in reversed(chain))):
                why = "The certificates are in the wrong order. Send them in the order of the file"
            elif body == want[1:]:
                why = "The message must start with an empty request context (one byte: 00)"
            else:
                at = next((i for i, (a, b) in enumerate(zip(want, body)) if a != b), min(len(want), len(body)))
                why = f"The Certificate message is wrong from offset {at} on (counted after the 4-byte message header)"
                dump = f"Expected at offset {at}: {want[at:at + 16].hex(' ') or '(the end)'}\nReceived at offset {at}: {body[at:at + 16].hex(' ') or '(the end)'}\n" + dump
            raise TestFailed(why, dump)

    def certificate_verify(self, cert):
        body = self.message(15)
        dump = "The message (without its header):\n" + hexdump(body)
        if body[:2] != u16(ECDSA_P256_SHA256):
            raise TestFailed("The CertificateVerify must start with the signature algorithm ecdsa_secp256r1_sha256 (04 03)", dump)
        if int.from_bytes(body[2:4], "big") != len(body) - 4:
            raise TestFailed(f"The signature should be {len(body) - 4} bytes long according to the message header, but its own length says {int.from_bytes(body[2:4], 'big')}", dump)
        if len(body) - 4 == 64 and x509.parse_signature(body[4:]) is None:
            raise TestFailed("The signature must be in DER format. This looks like the raw format: two 32-byte numbers", dump)
        signature = x509.parse_signature(body[4:])
        if signature is None:
            raise TestFailed("The signature isn't in DER format", dump)
        before = b"".join(message for _, message in self.transcript[:-1])
        th = sha256(before)
        spaces, context = b" " * 64, b"TLS 1.3, server CertificateVerify"
        content = spaces + context + b"\0" + th
        if ecdsa_verify(cert.public, content, *signature):
            return
        without = b"".join(message for _, message in self.transcript[:-2])
        mistakes = {
            "The signature covers only the transcript hash. The 64 spaces, the context string and the zero byte are missing": th,
            "The 64 spaces at the start of the signed content are missing": context + b"\0" + th,
            "The zero byte between the context string and the transcript hash is missing": spaces + context + th,
            "The signed content has the client's context string": spaces + b"TLS 1.3, client CertificateVerify\0" + th,
            "The Certificate message is missing from the transcript hash": spaces + context + b"\0" + sha256(without),
            "The signed content has the transcript itself in it instead of its hash": spaces + context + b"\0" + before,
            "The signed content was hashed twice. The library's signing function already hashes it": sha256(content),
        }
        for why, wrong in mistakes.items():
            if ecdsa_verify(cert.public, wrong, *signature):
                raise TestFailed("The signature in the CertificateVerify is wrong", why + ".")
        raise TestFailed("The signature in the CertificateVerify is wrong", f"The signed content should be:\n{hexdump(content, 200)}\n{dump}")

    def server_finished(self):
        before = self.data()
        body = self.message(20)
        secret = self.server_handshake.secret
        finished = expand_label(secret, "finished", b"", 32)
        want = hmac256(finished, sha256(before))
        if body != want:
            client = expand_label(self.client_handshake.secret, "finished", b"", 32)
            without = b"".join(message for _, message in self.transcript[:-2])
            mistakes = {
                "The HMAC key is the traffic secret itself. Derive the finished key from it first": hmac256(secret, sha256(before)),
                "The finished key was derived from the client's secret instead of yours": hmac256(client, sha256(before)),
                "The CertificateVerify is missing from the transcript hash": hmac256(finished, sha256(without)),
                "The HMAC covers the transcript itself instead of its hash": hmac256(finished, before),
                "This is the plain transcript hash, without HMAC": sha256(before),
            }
            why = next((f"\n{why}." for why, wrong in mistakes.items() if wrong == body), "")
            raise TestFailed("The verify data in your Finished message is wrong", compare(want, body) + why)
        if self.messages:
            raise TestFailed("The record has more data after the Finished message", hexdump(self.messages))
        th = sha256(self.data())
        self.client_app = Keys(expand_label(self.master, "c ap traffic", th, 32))
        self.server_app = Keys(expand_label(self.master, "s ap traffic", th, 32))
        self.reading = self.server_app

    def server_flight(self, alpn=None):
        """Everything from the ServerHello to the server's Finished."""
        self.server_hello()
        self.encrypted_extensions(alpn)
        self.certificate(self.h.chain)
        self.certificate_verify(self.h.chain[0])
        self.server_finished()

    def finished(self, wrong=False, tamper=False):
        key = expand_label(self.client_handshake.secret, "finished", b"", 32)
        data = hmac256(key, sha256(self.data()))
        if wrong:
            data = bytes([data[0] ^ 1]) + data[1:]
        message = handshake_message(20, data)
        prefix = b""
        if self.hello.session_id:  # like real clients: a leftover from older versions that servers have to ignore
            prefix = bytes([CHANGE_CIPHER_SPEC, 3, 3, 0, 1, 1])
        what = " with wrong verify data" if wrong else " in a tampered record" if tamper else ""
        self.log.plain(f"-> {'change_cipher_spec, ' if prefix else ''}Finished{what}")
        self.send(prefix + self.client_handshake.seal(HANDSHAKE, message, tamper=tamper))
        self.writing = self.client_app

    def connect(self, alpn=None):
        self.server_flight(alpn)
        self.finished()
        return self

    # --------------------------------------------------------------------- HTTP

    def write(self, data, **options):
        self.send(self.writing.seal(APPLICATION_DATA, data, **options))

    def read(self, expecting):
        """Returns the next application data. Returns None after a close_notify."""
        while True:
            kind, content = self.decrypt(self.need(expecting), expecting)
            if kind == APPLICATION_DATA:
                return content
            if kind == ALERT:
                if len(content) == 2 and content[1] == 0:
                    return None
                raise TestFailed(f"Expected {expecting}, but your server sent the alert {alert_name(content[-1] if content else -1)}")
            if content[:1] != b"\x04":  # session tickets are fine
                raise TestFailed(f"Expected {expecting}, got a handshake message", hexdump(content))

    def response(self, what, expected, status="200 OK"):
        """Reads an HTTP response and checks its body."""
        def more():
            data = self.read(f"the response to {what}")
            if data is None:
                raise TestFailed(f"Expected the response to {what}, but your server closed the connection with close_notify. "
                                 f"Received {len(self.http)} bytes so far")
            self.http += data

        while b"\r\n\r\n" not in self.http:
            if len(self.http) >= 5 and not self.http.startswith(b"HTTP/"):
                raise TestFailed(f"The response to {what} doesn't start with HTTP/", hexdump(self.http))
            more()
        head, self.http = self.http.split(b"\r\n\r\n", 1)
        lines = head.decode("latin1").split("\r\n")
        headers = {k.lower(): v.strip() for k, _, v in (line.partition(":") for line in lines[1:])}
        size = int(headers.get("content-length", 0))
        while len(self.http) < size:
            more()
        body, self.http = self.http[:size], self.http[size:]
        if lines[0] != f"HTTP/1.1 {status}":
            raise TestFailed(f"Wrong status line in the response to {what}", compare(f"HTTP/1.1 {status}", lines[0]))
        if body != expected:
            at = next((i for i, (a, b) in enumerate(zip(expected, body)) if a != b), min(len(expected), len(body)))
            raise TestFailed(f"Wrong body in the response to {what}: it has {len(body)} bytes (expected {len(expected)}), and the first difference is at offset {at}",
                             f"Expected there: {expected[at:at + 16].hex(' ')}\nReceived there: {body[at:at + 16].hex(' ')}")
        shown = body.decode().strip() if len(body) < 60 and body.isascii() else f"{size} bytes"
        self.log.success(f"✓ {what}: {status}, {shown}")

    def get(self, path, expected, status="200 OK", headers="", **options):
        self.log.plain(f"-> GET {path}")
        self.write(f"GET {path} HTTP/1.1\r\nHost: localhost\r\n{headers}\r\n".encode(), **options)
        self.response(f"GET {path}", expected, status)

    # ---------------------------------------------------------------- diagnosis

    def why_undecryptable(self, header, body):
        logged = self.why_secret_is_wrong()
        if logged:
            return logged
        # Is the tag there, but missing from the length?
        self.sock.settimeout(0.3)
        try:
            rest = self._receive(16)
        except socket.timeout:
            rest = b""
        for aad in (header, b"", header[:3] + u16(len(body) + 16)):
            if self.reading.aead.open(self.reading.nonce(self.reading.seq), body + rest, aad) is not None:
                return "The length in the record header must include the 16 bytes of the tag."
        if len(body) < 17:
            return (f"The record has only {len(body)} bytes after its header. An encrypted record has at least 17: "
                    f"the content type and the 16-byte tag.\n{hexdump(header + body)}")
        size = u16(len(body) - 16)
        aads = {"": header, "no additional data was used. It must be the 5-byte record header": b"",
                "the length in the additional data doesn't include the 16-byte tag": header[:3] + size}
        nonces = {
            "": lambda keys, seq: keys.nonce(seq),
            "the nonce is the IV itself, without the record number": lambda keys, seq: keys.iv,
            "the record number was XORed with the start of the IV instead of the end":
                lambda keys, seq: (int.from_bytes(keys.iv, "big") ^ seq << 32).to_bytes(12, "big"),
            "the nonce has the record number in little-endian order":
                lambda keys, seq: (int.from_bytes(keys.iv, "big") ^ int.from_bytes(seq.to_bytes(8, "little"), "big")).to_bytes(12, "big"),
        }
        names = {"client_handshake": "the client's handshake keys were used", "server_handshake": "your handshake keys were used",
                 "client_app": "the client's application keys were used", "server_app": "your application keys were used"}
        candidates = [(getattr(self, name), why) for name, why in names.items() if hasattr(self, name)]
        candidates.sort(key=lambda c: c[0] is not self.reading)
        right = self.reading.seq
        for (keys, key_why), seq, (nonce_why, nonce), (aad_why, aad) in itertools.product(
                candidates, [right, *(n for n in range(12) if n != right)], nonces.items(), aads.items()):
            if keys.aead.open(nonce(keys, seq), body, aad) is not None:
                reasons = [key_why] if keys is not self.reading else []
                reasons += [f"record number {seq} was used for the nonce instead of {right}"] if seq != right else []
                reasons += [why for why in (nonce_why, aad_why) if why]
                return "These things are wrong with the encryption:\n" + "\n".join(f"- {why}" for why in reasons)
        reading = self.reading
        return (f"Expected values for this record:\ntraffic secret: {reading.secret.hex()}\nkey:            {reading.key.hex()}\n"
                f"iv:             {reading.iv.hex()}\nnonce:          {reading.nonce(right).hex()}\nadditional data: {header.hex()}")

    def why_secret_is_wrong(self):
        """Looks for wrong secrets in the key log file, because they make everything after them fail."""
        logged = self.h.keylog().get(self.hello.random.hex(), {})
        for label, secret in self.expected_secrets().items():
            if label in logged and logged[label] != secret.hex():
                return f"According to your key log, {label} is wrong.\n" + compare(secret, logged[label]) + self.explain_secret(label, logged[label])
        return None

    def expected_secrets(self):
        secrets = {"CLIENT_HANDSHAKE_TRAFFIC_SECRET": self.client_handshake.secret, "SERVER_HANDSHAKE_TRAFFIC_SECRET": self.server_handshake.secret}
        if hasattr(self, "client_app"):
            secrets |= {"CLIENT_TRAFFIC_SECRET_0": self.client_app.secret, "SERVER_TRAFFIC_SECRET_0": self.server_app.secret}
        return secrets

    def explain_secret(self, label, received):
        """Tries common mistakes until one gives the received secret."""
        application = "HANDSHAKE" not in label
        mine, other = ("c", "s") if label.startswith("CLIENT") else ("s", "c")
        suffix = " ap traffic" if application else " hs traffic"
        zeros, derive = ZEROS, lambda secret, context=EMPTY_HASH: expand_label(secret, "derived", context, 32)
        if application:
            bases = {
                "": self.master,
                "the handshake secret was used instead of the master secret": self.handshake,
                'the "derived" step before the master secret is missing': hkdf_extract(self.handshake, zeros),
                'the context of "derived" must be the hash of an empty transcript, not empty': hkdf_extract(derive(self.handshake, b""), zeros),
                "the master secret was extracted from the shared secret again": hkdf_extract(derive(self.handshake), self.shared),
                "the salt and the input of HKDF-Extract are swapped for the master secret": hkdf_extract(zeros, derive(self.handshake)),
                "the input for the master secret must be 32 zero bytes, not empty": hkdf_extract(derive(self.handshake), b""),
            }
        else:
            bases = {
                "": self.handshake,
                "the early secret was used instead of the handshake secret": self.early,
                "the shared secret was used directly, without HKDF-Extract": self.shared,
                "the shared secret isn't in the handshake secret": hkdf_extract(derive(self.early), zeros),
                'the "derived" step before the handshake secret is missing': hkdf_extract(self.early, self.shared),
                "the salt for the handshake secret is zeros instead of the derived secret": hkdf_extract(zeros, self.shared),
                'the context of "derived" must be the hash of an empty transcript, not empty': hkdf_extract(derive(self.early, b""), self.shared),
                "the salt and the input of HKDF-Extract are swapped for the handshake secret": hkdf_extract(self.shared, derive(self.early)),
                "the byte order of the shared secret is reversed": hkdf_extract(derive(self.early), self.shared[::-1]),
            }
        names = [name for name, _ in self.transcript]
        parts = [message for _, message in self.transcript]
        hellos = names.index("ServerHello") + 1  # how many messages there are up to the ServerHello
        parts = parts[:names.index("Finished") + 1] if application else parts[:hellos]
        records = [bytes([HANDSHAKE, 3, 1 if i == 0 else 3]) + vec(2, message) for i, message in enumerate(parts[:hellos])]
        transcripts = {
            "": parts,
            "the transcript has only the ServerHello in it": parts[hellos - 1:hellos],
            "the transcript has only the ClientHello in it": parts[hellos - 2:hellos - 1],
            "the transcript includes the record headers": records + parts[hellos:],
            "the message headers (type and length) are missing from the transcript": [part[4:] for part in parts],
            "the ServerHello comes before the ClientHello in the transcript": [parts[hellos - 1], parts[hellos - 2]],
            "the transcript is empty": [],
        }
        if application:
            transcripts |= {
                "the transcript ends with the ServerHello. It must include everything up to your Finished": parts[:hellos],
                "your Finished message is missing from the transcript": parts[:-1],
            }
        contexts = {why: sha256(b"".join(messages)) for why, messages in transcripts.items()}
        contexts["the context is empty, but it should be the transcript hash"] = b""
        labels = {"": mine + suffix, "the client's and the server's secrets are swapped": other + suffix}
        found = None
        for (base_why, base), (context_why, context), (label_why, name) in itertools.product(bases.items(), contexts.items(), labels.items()):
            for prefix_why, prefix in {"": b"tls13 ", 'the "tls13 " prefix of the label is missing': b""}.items():
                if expand_label(base, name, context, 32, prefix).hex() == received:
                    reasons = [why for why in (base_why, context_why, label_why, prefix_why) if why]
                    if found is None or len(reasons) < len(found):
                        found = reasons
        return "\nIt looks like " + ", and ".join(found) + "." if found else ""
