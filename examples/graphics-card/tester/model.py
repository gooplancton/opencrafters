"""Reference models: video timing, TMDS, the monitor on the other end of the cable, and Pong."""

from sim import TestFailed

WIDTH, HEIGHT = 640, 480
H_TOTAL, V_TOTAL = 800, 525
FRAME = H_TOTAL * V_TOTAL


def timing(n):
    """(x, y, hsync, vsync, visible) for every cycle of one frame, starting at cycle n of it."""
    x, y = n % H_TOTAL, n // H_TOTAL % V_TOTAL
    return x, y, int(not 656 <= x < 752), int(not 490 <= y < 492), int(x < WIDTH and y < HEIGHT)


BARS = [0xFFFFFF, 0xFFFF00, 0x00FFFF, 0x00FF00, 0xFF00FF, 0xFF0000, 0x0000FF, 0x000000]
BAR_NAMES = ["white", "yellow", "cyan", "green", "magenta", "red", "blue", "black"]


def box_after(frames):
    """The position of the moving box: 4 pixels right and 2 down per frame, back and forth."""
    def bounce(distance, limit):
        d = distance % (2 * limit)
        return d if d <= limit else 2 * limit - d
    return bounce(4 * frames, 608), bounce(2 * frames, 448)


# ---------------------------------------------------------------- TMDS

CONTROL = [0b1101010100, 0b0010101011, 0b0101010100, 0b1010101011]


def minimize(data):
    ones = data.bit_count()
    xnor = ones > 4 or (ones == 4 and not data & 1)
    q = data & 1
    for i in range(1, 8):
        q |= ((q >> (i - 1) ^ data >> i ^ xnor) & 1) << i
    return q | (0 if xnor else 256)


def encode(data, balance):
    """Returns (word, new balance)."""
    q = minimize(data)
    plain = q >> 8 & 1
    excess = 2 * (q & 255).bit_count() - 8
    if balance == 0 or excess == 0:
        invert = not plain
    else:
        invert = (balance > 0) == (excess > 0)
    word = (512 if invert else 0) | (plain << 8) | ((q & 255) ^ (255 if invert else 0))
    return word, balance + 2 * word.bit_count() - 10


def decode(word):
    q = word & 255 ^ (255 if word & 512 else 0)
    return (q ^ (q << 1) ^ (0 if word & 256 else 254)) & 255


DECODE = [decode(w) for w in range(1024)]
CONTROL_OF = {w: i for i, w in enumerate(CONTROL)}
NAMES = ["blue", "green", "red"]


class Monitor:
    """Turns the bits on the four wires back into pixels, the way a real monitor does."""

    def __init__(self, wires):
        """wires: one value per bit time, {tmds_clk, tmds[2:0]} (None if unknown)"""
        if not isinstance(wires, bytes) and None in wires:
            at = next(i for i, w in enumerate(wires) if w is None)
            raise TestFailed(f"The wires carry an unknown value (x) at bit {at}. Is there a register without a reset value?")
        self._check_clock(wires)
        self.channels, starts = [], []
        for channel in range(3):
            words, start = self._align([w >> channel & 1 for w in wires], channel)
            self.channels.append(words)
            starts.append(start)
        if len(set(starts)) > 1:
            raise TestFailed("The channels don't start their words at the same time: a word starts at bit "
                             + ", ".join(f"{s} on tmds[{c}]" for c, s in enumerate(starts)) + " (counted modulo 10)")
        n = min(map(len, self.channels))
        blue, green, red = (c[:n] for c in self.channels)
        self.visible = [w not in CONTROL_OF for w in blue]
        for name, words in (("green", green), ("red", red)):
            for i, w in enumerate(words):
                if (w not in CONTROL_OF) != self.visible[i]:
                    raise TestFailed(f"At word {i}, channel 0 (blue) sends {'a pixel' if self.visible[i] else 'a control code'}, but the {name} channel sends {'a control code' if self.visible[i] else 'a pixel'}. "
                                     "All three channels must switch at the same time.")
        self.pixels = [DECODE[r] << 16 | DECODE[g] << 8 | DECODE[b] if v else None for r, g, b, v in zip(red, green, blue, self.visible)]
        self.syncs = [CONTROL_OF.get(w) for w in blue]  # 2 * vsync + hsync, or None during pixels

    def _check_clock(self, wires):
        clock = [w >> 3 & 1 for w in wires]
        n = len(clock) // 10 * 10
        period = clock[:10]
        if clock[:n] != period * (n // 10):
            raise TestFailed("tmds_clk doesn't repeat every 10 bits")
        if sum(period) != 5 or sum(period[i] != period[i - 1] for i in range(10)) != 2:
            raise TestFailed(f"tmds_clk should be 1 for five bits and 0 for five bits, but it repeats {''.join(map(str, period))}")

    def _align(self, bits, channel):
        """A word can start at any bit. Control codes are the only words with so many
        transitions, so the right alignment is the one where they show up."""
        def words_from(start, end):
            b = bits[start:start + (end - start) // 10 * 10]
            return [a | b << 1 | c << 2 | d << 3 | e << 4 | f << 5 | g << 6 | h << 7 | i << 8 | j << 9
                    for a, b, c, d, e, f, g, h, i, j in zip(*(b[k::10] for k in range(10)))]
        best = (0, 0)
        for start in range(10):
            words = words_from(start, min(len(bits), 100_000))  # a dozen lines are enough
            # Count runs of the same control code: a few can appear in pixels by chance.
            codes = sum(1 for p, w in zip(words, words[1:]) if p == w and w in CONTROL_OF)
            best = max(best, (codes, start), key=lambda b: b[0])
        if best[0] < 8:
            raise TestFailed(f"The monitor found no control codes on tmds[{channel}] ({NAMES[channel]}), so it can't tell where a word starts.\n"
                             "Between the lines, every channel has to repeat a control code. Is the lowest bit sent first?")
        return words_from(best[1], len(bits)), best[1]


# ---------------------------------------------------------------- Pong

LEFT_UP, LEFT_DOWN, RIGHT_UP, RIGHT_DOWN = 1, 2, 4, 8


class Pong:
    def __init__(self, font):
        self.font = font
        self.paddles = [208, 208]
        self.ball = [316, 236]
        self.dx, self.dy = 4, 4
        self.scores = [0, 0]
        self.events = []

    def step(self, buttons):
        self.events = []
        for side in (0, 1):
            up, down = buttons >> (2 * side) & 1, buttons >> (2 * side + 1) & 1
            self.paddles[side] = min(416, max(0, self.paddles[side] + 4 * (down - up)))
        x, y = self.ball[0] + self.dx, self.ball[1] + self.dy
        self.ball = [x, y]
        if y in (0, 472):
            self.dy = -self.dy
            self.events.append("bounced off the top" if y == 0 else "bounced off the bottom")
        for side, edge in ((0, 40), (1, 592)):
            if x == edge and self.paddles[side] - 8 < y < self.paddles[side] + 64 and (self.dx < 0) == (side == 0):
                self.dx = -self.dx
                self.events.append(f"hit the {('left', 'right')[side]} paddle")
        if x in (0, 632):
            winner = 1 if x == 0 else 0
            self.scores[winner] = (self.scores[winner] + 1) % 10
            self.ball = [316, 236]
            self.dx = -self.dx
            self.events.append(f"{('left', 'right')[winner]} player scored")

    def pixel(self, x, y):
        for side, left in ((0, 32), (1, 600)):
            if left <= x < left + 8 and self.paddles[side] <= y < self.paddles[side] + 64:
                return 1
        if self.ball[0] <= x < self.ball[0] + 8 and self.ball[1] <= y < self.ball[1] + 8:
            return 1
        if 318 <= x < 322 and not y & 16:
            return 1
        if 16 <= y < 48:
            for side, left in ((0, 256), (1, 352)):
                if left <= x < left + 32:
                    return self.font[(48 + self.scores[side]) * 8 + (y - 16) // 4] >> (7 - (x - left) // 4) & 1
        return 0

    def describe(self):
        return f"left paddle at y={self.paddles[0]}, right paddle at y={self.paddles[1]}, ball at ({self.ball[0]}, {self.ball[1]}), score {self.scores[0]}:{self.scores[1]}"
