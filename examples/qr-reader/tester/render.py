"""Draws QR symbols into grayscale images: flat scans, and simulated photos."""

import math


def pgm(width, height, pixels, header=None):
    return (header or f"P5\n{width} {height}\n255\n").encode() + bytes(pixels)


def flat(rng, modules, scale, *, dark=(0, 0), light=(255, 255)):
    """An upright, axis-aligned symbol with `scale` pixels per module.

    dark and light are the ranges pixel values are drawn from. Returns
    (width, height, pixels, left, top)."""
    size = len(modules) * scale
    quiet = [rng.randint(4 * scale, 7 * scale) for _ in range(4)]
    left, top, right, bottom = quiet
    width, height = left + size + right, top + size + bottom

    def shades(lo_hi, n):
        lo, hi = lo_hi
        return bytes([lo]) * n if lo == hi else bytes(rng.choices(range(lo, hi + 1), k=n))

    out = bytearray(shades(light, width * top))
    for row in modules:
        for _ in range(scale):
            out += shades(light, left)
            for cell in row:
                out += shades(dark if cell else light, scale)
            out += shades(light, right)
    out += shades(light, width * bottom)
    return width, height, out, left, top


# ---------------------------------------------------------------- photos


def solve(a, b):
    """Solves a linear system with Gaussian elimination."""
    n = len(b)
    m = [row[:] + [v] for row, v in zip(a, b)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[p] = m[p], m[i]
        for r in range(n):
            if r != i:
                f = m[r][i] / m[i][i]
                m[r] = [x - f * y for x, y in zip(m[r], m[i])]
    return [m[i][n] / m[i][i] for i in range(n)]


def homography(src, dst):
    """The perspective transform that maps 4 points to 4 points, as 9 coefficients."""
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        a += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    return solve(a, b) + [1.0]


def project(h, x, y):
    w = h[6] * x + h[7] * y + h[8]
    return (h[0] * x + h[1] * y + h[2]) / w, (h[3] * x + h[4] * y + h[5]) / w


# How far (in modules) the bottom right alignment pattern may be from where the
# three finder patterns alone (a parallelogram) say it is. Stage descriptions
# promise 4 or less.
MAX_ALIGNMENT_OFFSET = 3.5


# Where a shadow begins, as a share of the symbol's extent. It ends just as far
# from the other side, so both sides have a strip with even light.
SHADOW_START = 0.1


class Photo:
    """A symbol seen by a camera: rotated, tilted, badly lit, noisy, among other things."""

    def __init__(self, rng, modules, *, module_px=(5.0, 7.0), angle=None, tilt=0.0, clutter=True,
                 dark=40, light=225, shade=1.0, noise=0.0, blur=False):
        self.n = n = len(modules)
        px = rng.uniform(*module_px)
        self.angle = rng.uniform(0, 360) if angle is None else angle
        side = n * px
        while True:
            t = math.radians(self.angle)
            quad = []
            for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
                x, y = x + rng.uniform(-tilt, tilt), y + rng.uniform(-tilt, tilt)
                quad.append((side * (x * math.cos(t) - y * math.sin(t)), side * (x * math.sin(t) + y * math.cos(t))))
            square = [(0, 0), (n, 0), (n, n), (0, n)]
            h = homography(square, quad)
            if not tilt or self._alignment_offset(h) <= MAX_ALIGNMENT_OFFSET:
                break
        margin = 5.5 * px
        ox = margin + rng.uniform(0, 5 * px) - min(x for x, _ in quad)
        oy = margin + rng.uniform(0, 5 * px) - min(y for _, y in quad)
        quad = [(x + ox, y + oy) for x, y in quad]
        self.width = int(max(x for x, _ in quad) + margin + rng.uniform(0, 5 * px))
        self.height = int(max(y for _, y in quad) + margin + rng.uniform(0, 5 * px))
        self.module_px = px
        self.forward = homography(square, quad)
        self.inverse = homography(quad, square)
        self.finders = [project(self.forward, *p) for p in ((3.5, 3.5), (n - 3.5, 3.5), (3.5, n - 3.5))]
        self.quad = quad
        self.pixels = self._draw(rng, modules, clutter, dark, light, shade, noise, blur)

    def _alignment_offset(self, h):
        n = self.n
        tl, tr, bl = (project(h, *p) for p in ((3.5, 3.5), (n - 3.5, 3.5), (3.5, n - 3.5)))
        k = (n - 10) / (n - 7)
        guess = [a + k * (b - a) + k * (c - a) for a, b, c in zip(tl, tr, bl)]
        real = project(h, n - 6.5, n - 6.5)
        px = min(math.dist(tl, tr), math.dist(tl, bl)) / (n - 7)
        return math.dist(guess, real) / px

    def _bars(self, rng):
        """Dark bars (like lines of text) outside the symbol and its quiet zone."""
        bars, px = [], self.module_px
        for _ in range(40):
            w, h = rng.uniform(3, 16) * px, rng.uniform(1, 2.5) * px
            x, y = rng.uniform(0, self.width - w), rng.uniform(0, self.height - h)
            clear = True
            for i in range(9):
                for j in range(4):
                    u, v = project(self.inverse, x + w * i / 8, y + h * j / 3)
                    if -4.5 < u < self.n + 4.5 and -4.5 < v < self.n + 4.5:
                        clear = False
            # Keep bars apart, so they don't form patterns
            if clear and all(x > a + c + 2 * px or a > x + w + 2 * px or y > b + d + 2 * px or b > y + h + 2 * px for a, b, c, d in bars):
                bars.append((x, y, w, h))
            if len(bars) == 6:
                break
        return bars

    def _draw(self, rng, modules, clutter, dark, light, shade, noise, blur):
        width, height, n = self.width, self.height, self.n
        a, b, c, d, e, f, g, h, i = self.inverse
        cover = [[0] * width for _ in range(height)]  # dark subpixels (0-4) per pixel
        for sy in range(2 * height):
            y = sy / 2 + 0.25
            row = cover[sy // 2]
            u0, v0, w0 = b * y + c, e * y + f, h * y + i
            for sx in range(2 * width):
                x = sx / 2 + 0.25
                w = g * x + w0
                u = (a * x + u0) / w
                if 0 <= u < n:
                    v = (d * x + v0) / w
                    if 0 <= v < n and modules[int(v)][int(u)]:
                        row[sx >> 1] += 1
        if clutter:
            for x, y, w, bh in self._bars(rng):
                for yy in range(int(y), int(y + bh)):
                    for xx in range(int(x), int(x + w)):
                        cover[yy][xx] = 4
        if blur:  # a light [1 2 1] blur in both directions
            for _ in range(2):
                cover = [[(p + 2 * q + r) / 4 for p, q, r in zip([row[0]] + row, row, row[1:] + [row[-1]])] for row in cover]
                cover = [list(col) for col in zip(*cover)]
        # One side of the symbol is in the shade: the light goes from 1 to
        # `shade` across it, in a random direction.
        t = rng.uniform(0, 2 * math.pi)
        dx, dy = math.cos(t), math.sin(t)
        corners = [x * dx + y * dy for x, y in self.quad]
        lo, span = min(corners), max(corners) - min(corners)
        start, span = lo + SHADOW_START * span, (1 - 2 * SHADOW_START) * span
        out = bytearray()
        for y, row in enumerate(cover):
            for x, dark_part in enumerate(row):
                v = light + (dark - light) * dark_part / 4
                if shade < 1:
                    v *= shade ** max(0, min(1, (x * dx + y * dy - start) / span))
                if noise:
                    v += rng.gauss(0, noise)
                out.append(max(0, min(255, round(v))))
        return out

    def pgm(self):
        return pgm(self.width, self.height, self.pixels)
