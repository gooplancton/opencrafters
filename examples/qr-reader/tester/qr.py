"""A small QR code encoder (model 2, versions 1 to 10), used to generate test symbols.

Supports numeric, alphanumeric and byte segments, every error correction level
and every mask. `Symbol` keeps the intermediate results (codewords, blocks,
module positions) so that failures can be explained.
"""

LEVELS = "LMQH"
LEVEL_BITS = {"L": 0b01, "M": 0b00, "Q": 0b11, "H": 0b10}
ALPHANUMERIC = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"
ALIGNMENT = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
             7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50]}

# (version, level) -> (error correction codewords per block, [(blocks, data codewords per block), ...])
BLOCKS = {
    (1, "L"): (7, [(1, 19)]), (1, "M"): (10, [(1, 16)]), (1, "Q"): (13, [(1, 13)]), (1, "H"): (17, [(1, 9)]),
    (2, "L"): (10, [(1, 34)]), (2, "M"): (16, [(1, 28)]), (2, "Q"): (22, [(1, 22)]), (2, "H"): (28, [(1, 16)]),
    (3, "L"): (15, [(1, 55)]), (3, "M"): (26, [(1, 44)]), (3, "Q"): (18, [(2, 17)]), (3, "H"): (22, [(2, 13)]),
    (4, "L"): (20, [(1, 80)]), (4, "M"): (18, [(2, 32)]), (4, "Q"): (26, [(2, 24)]), (4, "H"): (16, [(4, 9)]),
    (5, "L"): (26, [(1, 108)]), (5, "M"): (24, [(2, 43)]), (5, "Q"): (18, [(2, 15), (2, 16)]), (5, "H"): (22, [(2, 11), (2, 12)]),
    (6, "L"): (18, [(2, 68)]), (6, "M"): (16, [(4, 27)]), (6, "Q"): (24, [(4, 19)]), (6, "H"): (28, [(4, 15)]),
    (7, "L"): (20, [(2, 78)]), (7, "M"): (18, [(4, 31)]), (7, "Q"): (18, [(2, 14), (4, 15)]), (7, "H"): (26, [(4, 13), (1, 14)]),
    (8, "L"): (24, [(2, 97)]), (8, "M"): (22, [(2, 38), (2, 39)]), (8, "Q"): (22, [(4, 18), (2, 19)]), (8, "H"): (26, [(4, 14), (2, 15)]),
    (9, "L"): (30, [(2, 116)]), (9, "M"): (22, [(3, 36), (2, 37)]), (9, "Q"): (20, [(4, 16), (4, 17)]), (9, "H"): (24, [(4, 12), (4, 13)]),
    (10, "L"): (18, [(2, 68), (2, 69)]), (10, "M"): (26, [(4, 43), (1, 44)]), (10, "Q"): (24, [(6, 19), (2, 20)]), (10, "H"): (28, [(6, 15), (2, 16)]),
}

MASKS = [
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
]

# ---------------------------------------------------------------- GF(256)

EXP, LOG = [0] * 512, [0] * 256
_x = 1
for _i in range(255):
    EXP[_i] = EXP[_i + 255] = _x
    LOG[_x] = _i
    _x = (_x << 1) ^ (0x11D if _x & 0x80 else 0)


def gf_mul(a, b):
    return EXP[LOG[a] + LOG[b]] if a and b else 0


def rs_encode(data, n):
    """The n error correction codewords of a block."""
    gen = [1]
    for i in range(n):
        gen = [a ^ gf_mul(b, EXP[i]) for a, b in zip(gen + [0], [0] + gen)]
    rem = [0] * n
    for byte in data:
        factor = byte ^ rem[0]
        rem = [r ^ gf_mul(g, factor) for r, g in zip(rem[1:] + [0], gen[1:])]
    return rem


def syndromes(block, n):
    out = []
    for i in range(n):
        s = 0
        for byte in block:
            s = gf_mul(s, EXP[i]) ^ byte
        out.append(s)
    return out


# ---------------------------------------------------------------- bit strings


def bits_of(value, n):
    return [(value >> i) & 1 for i in range(n - 1, -1, -1)]


def bch(value, poly, total_bits, degree):
    rem = value << degree
    for shift in range(total_bits - 1, degree - 1, -1):
        if rem >> shift & 1:
            rem ^= poly << (shift - degree)
    return value << degree | rem


def format_word(level, mask):
    """The 15 format bits (after XORing with the fixed pattern)."""
    return bch(LEVEL_BITS[level] << 3 | mask, 0b10100110111, 15, 10) ^ 0b101010000010010


FORMAT_WORDS = [format_word(level, mask) for level in LEVELS for mask in range(8)]


def version_word(version):
    return bch(version, 0b1111100100101, 18, 12)


def count_bits(mode, version):
    return {"numeric": 10, "alphanumeric": 9, "byte": 8}[mode] if version < 10 else {"numeric": 12, "alphanumeric": 11, "byte": 16}[mode]


def segment_bits(mode, text, version):
    if mode == "numeric":
        bits = bits_of(0b0001, 4) + bits_of(len(text), count_bits(mode, version))
        for i in range(0, len(text), 3):
            chunk = text[i:i + 3]
            bits += bits_of(int(chunk), 3 * len(chunk) + 1)
    elif mode == "alphanumeric":
        bits = bits_of(0b0010, 4) + bits_of(len(text), count_bits(mode, version))
        for i in range(0, len(text), 2):
            codes = [ALPHANUMERIC.index(ch) for ch in text[i:i + 2]]
            bits += bits_of(codes[0] * 45 + codes[1], 11) if len(codes) == 2 else bits_of(codes[0], 6)
    else:
        raw = text.encode()
        bits = bits_of(0b0100, 4) + bits_of(len(raw), count_bits(mode, version))
        for byte in raw:
            bits += bits_of(byte, 8)
    return bits


def data_capacity(version, level):
    """Number of data codewords."""
    return sum(n * k for n, k in BLOCKS[version, level][1])


def segments_fit(segments, version, level):
    return sum(len(segment_bits(m, t, version)) for m, t in segments) <= 8 * data_capacity(version, level)


# ---------------------------------------------------------------- the matrix


def function_patterns(version):
    """(modules, kind): the fixed modules, and what each module is for (None: data)."""
    size = 17 + 4 * version
    m = [[0] * size for _ in range(size)]
    kind = [[None] * size for _ in range(size)]

    def put(r, c, value, what):
        if 0 <= r < size and 0 <= c < size:
            m[r][c], kind[r][c] = value, what

    for r0, c0 in ((0, 0), (0, size - 7), (size - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                ring = max(abs(r - 3), abs(c - 3))
                put(r0 + r, c0 + c, int(ring in (0, 1, 3)), "finder pattern" if ring < 4 else "separator")
    for i in range(8, size - 8):
        put(6, i, 1 - i % 2, "timing pattern")
        put(i, 6, 1 - i % 2, "timing pattern")
    pos = ALIGNMENT[version]
    for r0 in pos:
        for c0 in pos:
            if (r0, c0) in ((6, 6), (6, size - 7), (size - 7, 6)):
                continue
            for r in range(-2, 3):
                for c in range(-2, 3):
                    put(r0 + r, c0 + c, int(max(abs(r), abs(c)) != 1), "alignment pattern")
    for copy in format_positions(size):
        for r, c in copy:
            put(r, c, 0, "format information")
    put(size - 8, 8, 1, "dark module")
    if version >= 7:
        word = version_word(version)
        for i in range(18):
            bit = word >> i & 1
            put(i // 3, size - 11 + i % 3, bit, "version information")
            put(size - 11 + i % 3, i // 3, bit, "version information")
    return m, kind


def format_positions(size):
    """(row, column) of the format bits, most significant (bit 14) first, for both copies."""
    first = [(8, c) for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [(r, 8) for r in (7, 5, 4, 3, 2, 1, 0)]
    second = [(size - 1 - i, 8) for i in range(7)] + [(8, size - 8 + i) for i in range(8)]
    return first, second


def data_positions(kind):
    """(row, column) of the data modules in the order bits are stored."""
    size = len(kind)
    out, up, right = [], True, size - 1
    while right > 0:
        if right == 6:
            right -= 1
        for r in (range(size - 1, -1, -1) if up else range(size)):
            for c in (right, right - 1):
                if kind[r][c] is None:
                    out.append((r, c))
        up = not up
        right -= 2
    return out


def penalty(m):
    size, score = len(m), 0
    for lines in (m, list(zip(*m))):
        for line in lines:
            s = "".join(map(str, line))
            run = 1
            for a, b in zip(s, s[1:] + "x"):
                if a == b:
                    run += 1
                else:
                    score += run - 2 if run >= 5 else 0
                    run = 1
            for pat in ("10111010000", "00001011101"):
                score += 40 * sum(s.startswith(pat, i) for i in range(size - 10))
    for r in range(size - 1):
        for c in range(size - 1):
            score += 3 * (m[r][c] == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1])
    dark = sum(map(sum, m)) * 100 / size ** 2
    return score + 10 * int(abs(dark - 50) / 5)


class Symbol:
    """A QR code. mask=None picks the mask with the lowest penalty, like real encoders."""

    def __init__(self, segments, version, level, mask=None):
        self.segments, self.version, self.level = segments, version, level
        self.size = 17 + 4 * version
        self.text = "".join(t for _, t in segments)
        self.ec_len, groups = BLOCKS[version, level]

        capacity = 8 * data_capacity(version, level)
        bits = [b for mode, text in segments for b in segment_bits(mode, text, version)]
        assert len(bits) <= capacity, "the segments don't fit"
        bits += [0] * min(4, capacity - len(bits))
        bits += [0] * (-len(bits) % 8)
        self.data = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
        while len(self.data) < capacity // 8:
            self.data += [0xEC, 0x11][:capacity // 8 - len(self.data)]

        self.blocks, at = [], 0  # each block: data followed by error correction
        self.data_lens = [k for n, k in groups for _ in range(n)]
        for k in self.data_lens:
            chunk = self.data[at:at + k]
            self.blocks.append(chunk + rs_encode(chunk, self.ec_len))
            at += k
        # order[i] = (block, index in block) of the i-th codeword in the symbol
        self.order = [(b, i) for i in range(max(self.data_lens)) for b, k in enumerate(self.data_lens) if i < k]
        self.order += [(b, k + i) for i in range(self.ec_len) for b, k in enumerate(self.data_lens)]

        self.base, self.kind = function_patterns(version)
        self.positions = data_positions(self.kind)
        if mask is None:
            mask = min(range(8), key=lambda k: penalty(self.build(k)))
        self.mask = mask
        self.modules = self.build(mask)

    @property
    def codewords(self):
        return [self.blocks[b][i] for b, i in self.order]

    def build(self, mask):
        m = [row[:] for row in self.base]
        bits = [b for word in self.codewords for b in bits_of(word, 8)]
        bits += [0] * (len(self.positions) - len(bits))  # remainder bits
        for (r, c), bit in zip(self.positions, bits):
            m[r][c] = bit ^ MASKS[mask](r, c)
        word = format_word(self.level, mask)
        for copy in format_positions(self.size):
            for (r, c), bit in zip(copy, bits_of(word, 15)):
                m[r][c] = bit
        return m

    def damage_codeword(self, index, flips):
        """XORs codeword `index` (in symbol order) with `flips`."""
        b, i = self.order[index]
        self.blocks[b][i] ^= flips
        for (r, c), bit in zip(self.positions[8 * index:8 * index + 8], bits_of(flips, 8)):
            self.modules[r][c] ^= bit

    def paint(self, cells, value):
        """Paints data modules (other modules are left alone)."""
        index = {pos: i for i, pos in enumerate(self.positions)}
        for r, c in cells:
            i = index.get((r, c))
            if i is None or self.modules[r][c] == value:
                continue
            if i // 8 < len(self.order):
                self.damage_codeword(i // 8, 0x80 >> i % 8)
            else:
                self.modules[r][c] = value

    def unmasked(self):
        return [[self.modules[r][c] ^ (self.kind[r][c] is None and MASKS[self.mask](r, c))
                 for c in range(self.size)] for r in range(self.size)]

    def describe(self):
        segs = ", ".join(f"{mode} ({len(text.encode())})" for mode, text in self.segments)
        return f"version {self.version}-{self.level}, mask {self.mask}, segments: {segs}"
