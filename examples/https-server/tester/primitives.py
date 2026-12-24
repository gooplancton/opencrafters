"""The cryptography the tester needs, in plain Python (standard library only).

It's slow and not hardened against anything, which is fine for a tester.
"""

import hashlib
import hmac
import struct

# ------------------------------------------------------------- hashes and keys


def sha256(data):
    return hashlib.sha256(data).digest()


def hmac256(key, data):
    return hmac.new(key, data, hashlib.sha256).digest()


def hkdf_extract(salt, secret):
    return hmac256(salt, secret)


def hkdf_expand(secret, info, length):
    out, block, n = b"", b"", 0
    while len(out) < length:
        n += 1
        block = hmac256(secret, block + info + bytes([n]))
        out += block
    return out[:length]


def expand_label(secret, label, context, length, prefix=b"tls13 "):
    label = prefix + label.encode()
    return hkdf_expand(secret, struct.pack(">HB", length, len(label)) + label + bytes([len(context)]) + context, length)


# ------------------------------------------------------------------- X25519

P25519 = 2**255 - 19


def x25519(private, public):
    k = int.from_bytes(private, "little")
    k = (k & ~7 & ((1 << 255) - 1)) | (1 << 254)
    u = int.from_bytes(public, "little") & ((1 << 255) - 1)
    p = P25519
    x2, z2, x3, z3, swap = 1, 0, u, 1, 0
    for t in range(254, -1, -1):
        bit = k >> t & 1
        if swap ^ bit:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b, c, d = x2 + z2, x2 - z2, x3 + z3, x3 - z3
        aa, bb, da, cb = a * a % p, b * b % p, d * a % p, c * b % p
        e = aa - bb
        x3, z3 = (da + cb) ** 2 % p, u * (da - cb) ** 2 % p
        x2, z2 = aa * bb % p, e * (aa + 121665 * e) % p
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, p - 2, p) % p).to_bytes(32, "little")


def x25519_public(private):
    return x25519(private, (9).to_bytes(32, "little"))


# ------------------------------------------------------------------ AES-GCM


def _tables():
    sbox, p, q = [0x63] + [0] * 255, 1, 1
    while True:  # p runs through all non-zero values, and q is always its inverse
        p = p ^ (p << 1) & 0xFF ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        rot = lambda x, n: (x << n | x >> (8 - n)) & 0xFF  # noqa: E731
        sbox[p] = q ^ rot(q, 1) ^ rot(q, 2) ^ rot(q, 3) ^ rot(q, 4) ^ 0x63
        if p == 1:
            break
    t = [[], [], [], []]
    for s in sbox:
        s2 = (s << 1) ^ (0x11B if s & 0x80 else 0)
        word = s2 << 24 | s << 16 | s << 8 | s2 ^ s
        for i in range(4):
            t[i].append((word >> 8 * i | word << (32 - 8 * i)) & 0xFFFFFFFF)
    return sbox, t


SBOX, (T0, T1, T2, T3) = _tables()
GCM_R = 0xE1 << 120
# What falls off the right when a GHASH value is shifted by 4 bits
GHASH_REDUCE = []
for _low in range(16):
    _v = _low
    for _ in range(4):
        _v = _v >> 1 ^ (GCM_R if _v & 1 else 0)
    GHASH_REDUCE.append(_v)


class AesGcm:
    """AES-128-GCM with 12-byte nonces and 16-byte tags."""

    def __init__(self, key):
        w, rcon = list(struct.unpack(">4I", key)), 1
        for i in range(4, 44):
            t = w[i - 1]
            if i % 4 == 0:
                t = (t << 8 | t >> 24) & 0xFFFFFFFF
                t = SBOX[t >> 24] << 24 | SBOX[t >> 16 & 255] << 16 | SBOX[t >> 8 & 255] << 8 | SBOX[t & 255]
                t ^= rcon << 24
                rcon = rcon << 1 ^ (0x11B if rcon & 0x80 else 0)
            w.append(w[i - 4] ^ t)
        self.w = w
        h = int.from_bytes(self._block(0, 0, 0, 0), "big")
        self.m = [0] * 16
        for bit in (8, 4, 2, 1):
            self.m[bit] = h
            h = h >> 1 ^ (GCM_R if h & 1 else 0)
        for i in range(16):
            if i & (i - 1):
                self.m[i] = self.m[i & (i - 1)] ^ self.m[i & -i]

    def _block(self, a, b, c, d):
        w = self.w
        a, b, c, d = a ^ w[0], b ^ w[1], c ^ w[2], d ^ w[3]
        for i in range(4, 40, 4):
            a, b, c, d = (
                T0[a >> 24] ^ T1[b >> 16 & 255] ^ T2[c >> 8 & 255] ^ T3[d & 255] ^ w[i],
                T0[b >> 24] ^ T1[c >> 16 & 255] ^ T2[d >> 8 & 255] ^ T3[a & 255] ^ w[i + 1],
                T0[c >> 24] ^ T1[d >> 16 & 255] ^ T2[a >> 8 & 255] ^ T3[b & 255] ^ w[i + 2],
                T0[d >> 24] ^ T1[a >> 16 & 255] ^ T2[b >> 8 & 255] ^ T3[c & 255] ^ w[i + 3],
            )
        s = SBOX
        return struct.pack(
            ">4I",
            (s[a >> 24] << 24 | s[b >> 16 & 255] << 16 | s[c >> 8 & 255] << 8 | s[d & 255]) ^ w[40],
            (s[b >> 24] << 24 | s[c >> 16 & 255] << 16 | s[d >> 8 & 255] << 8 | s[a & 255]) ^ w[41],
            (s[c >> 24] << 24 | s[d >> 16 & 255] << 16 | s[a >> 8 & 255] << 8 | s[b & 255]) ^ w[42],
            (s[d >> 24] << 24 | s[a >> 16 & 255] << 16 | s[b >> 8 & 255] << 8 | s[c & 255]) ^ w[43],
        )

    def _tag(self, nonce, aad, ciphertext):
        y, m, reduce = 0, self.m, GHASH_REDUCE
        pad = lambda d: d + bytes(-len(d) % 16)  # noqa: E731
        data = pad(aad) + pad(ciphertext) + struct.pack(">QQ", len(aad) * 8, len(ciphertext) * 8)
        for i in range(0, len(data), 16):
            y ^= int.from_bytes(data[i:i + 16], "big")
            z = 0
            for _ in range(32):
                z = z >> 4 ^ reduce[z & 15] ^ m[y & 15]
                y >>= 4
            y = z
        mask = int.from_bytes(self._block(*struct.unpack(">3I", nonce), 1), "big")
        return (y ^ mask).to_bytes(16, "big")

    def _ctr(self, nonce, data):
        a, b, c = struct.unpack(">3I", nonce)
        stream = b"".join(self._block(a, b, c, i) for i in range(2, 2 + (len(data) + 15) // 16))[:len(data)]
        return (int.from_bytes(data, "big") ^ int.from_bytes(stream, "big")).to_bytes(len(data), "big")

    def seal(self, nonce, plaintext, aad):
        ciphertext = self._ctr(nonce, plaintext)
        return ciphertext + self._tag(nonce, aad, ciphertext)

    def open(self, nonce, sealed, aad):
        """Returns the plaintext, or None if the tag is wrong."""
        ciphertext, tag = sealed[:-16], sealed[-16:]
        if len(tag) != 16 or self._tag(nonce, aad, ciphertext) != tag:
            return None
        return self._ctr(nonce, ciphertext)


# ------------------------------------------------------- ECDSA on curve P-256

P = 2**256 - 2**224 + 2**192 + 2**96 - 1
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
     0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def _add(a, b):
    if a is None or b is None:
        return a or b
    if a[0] == b[0]:
        if (a[1] + b[1]) % P == 0:
            return None
        slope = 3 * (a[0] * a[0] - 1) * pow(2 * a[1], P - 2, P)  # the curve's a is -3
    else:
        slope = (b[1] - a[1]) * pow(b[0] - a[0], P - 2, P)
    x = (slope * slope - a[0] - b[0]) % P
    return x, (slope * (a[0] - x) - a[1]) % P


def _multiply(k, point):
    result = None
    while k:
        if k & 1:
            result = _add(result, point)
        point = _add(point, point)
        k >>= 1
    return result


def p256_public(private):
    return _multiply(private, G)


def ecdsa_sign(private, message, rng):
    z = int.from_bytes(sha256(message), "big")
    k = rng.randrange(1, N)
    r = _multiply(k, G)[0] % N
    return r, pow(k, N - 2, N) * (z + r * private) % N


def ecdsa_verify(public, message, r, s):
    if not (0 < r < N and 0 < s < N):
        return False
    z, w = int.from_bytes(sha256(message), "big"), pow(s, N - 2, N)
    point = _add(_multiply(z * w % N, G), _multiply(r * w % N, public))
    return point is not None and point[0] % N == r
