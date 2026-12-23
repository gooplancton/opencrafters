"""Things to draw: a palette, 16x16 tiles and sprites. Written for this course."""

PALETTE = [0x101820, 0x28406A, 0x7A2850, 0x18794E, 0x9A5A34, 0x5A6070, 0xB8C0CC, 0xFFFFFF,
           0xE5484D, 0xF5A524, 0xFFE066, 0x46C46C, 0x5AB0F5, 0x8A7FB0, 0xF08CB4, 0xF7CFA8]


def rows(art):
    """16 lines of hex digits ("." is color 0) as 64-bit values, leftmost pixel in the highest bits."""
    lines = art.split()
    assert len(lines) == 16 and all(len(l) == 16 for l in lines), art
    return [int(l.replace(".", "0"), 16) for l in lines]


def fill(function):
    return [sum(function(x, y) << (4 * (15 - x)) for x in range(16)) for y in range(16)]


SKY = fill(lambda x, y: 12)
CLOUD_LEFT = fill(lambda x, y: 7 if (x - 15) ** 2 / 170 + (y - 10) ** 2 / 40 < 1 and y < 13 else 12)
CLOUD_RIGHT = fill(lambda x, y: 7 if x ** 2 / 170 + (y - 10) ** 2 / 40 < 1 and y < 13 else 12)
GRASS = fill(lambda x, y: 11 if y < 4 or (y < 7 and (x * 5 + y * 3) % 7 < 3) else 4)
DIRT = fill(lambda x, y: 9 if (x * 7 + y * 11) % 23 == 0 else 4)
BRICK = fill(lambda x, y: 6 if y % 8 == 7 or (x + (8 if y // 8 else 0)) % 16 == 15 else 8)
WATER = fill(lambda x, y: 7 if (y == 2 and x % 8 < 4) or (y == 9 and (x + 4) % 8 < 3) else 1)
LETTER = fill(lambda x, y: 10 if x in (0, 15) or y in (0, 15) else 9 if (x in (5, 6) or y in (5, 6)) and 3 < x < 12 and 3 < y < 12 else 4)
TILES = [SKY, CLOUD_LEFT, CLOUD_RIGHT, GRASS, DIRT, BRICK, WATER, LETTER]

GHOST = rows("""
......8888......
....88888888....
...8888888888...
..888888888888..
..877888877888..
..777788777788..
..771188771188..
.88771887718888.
.88888888888888.
.88888888888888.
.88888888888888.
.88888888888888.
.88888888888888.
.88888888888888.
.88.888..888.88.
.8...88..88...8.""")
SHIP = rows("""
.......7........
.......77.......
......7667......
......7667......
.....76cc67.....
.....76cc67.....
.....766667.....
....76666667....
....76666667....
...7666666667...
..766686686667..
.76668866886667.
.76688866888667.
.777..9999..777.
......9aa9......
.......aa.......""")
HEART = rows("""
................
..888....8888...
.87788..888888..
877888888888888.
8788888888888888
8888888888888888
8888888888888888
.88888888888888.
.88888888888888.
..888888888888..
...8888888888...
....88888888....
.....888888.....
......8888......
.......88.......
................""")
FISH = rows("""
................
................
......9999......
....99999999....
9..999999999....
99.9999997799...
99999999997199..
9999999999779999
99999999999999..
99.99999999999..
9..999999999....
....99999999....
......9999......
................
................
................""")
SPRITES = [GHOST, SHIP, HEART, FISH]


def memory(images, count):
    """Rows of all images one after another; unused images are filled with stripes."""
    out = [row for image in images for row in image]
    while len(out) < count * 16:
        out.append(0x1234567890ABCDEF if len(out) % 2 else 0xFEDCBA0987654321)
    return out


def landscape(rng):
    """A 64x32 tile map."""
    grid = [[0] * 64 for _ in range(32)]
    height = 22
    for x in range(64):
        height = max(17, min(27, height + rng.choice([-1, 0, 0, 1])))
        for y in range(height, 32):
            grid[y][x] = 3 if y == height else 4
        if height >= 26:
            grid[height - 1][x] = 6
    for _ in range(12):
        x, y = rng.randrange(63), rng.randrange(1, 12)
        if grid[y][x] == grid[y][x + 1] == 0:
            grid[y][x], grid[y][x + 1] = 1, 2
    for _ in range(9):
        x, y, n = rng.randrange(58), rng.randrange(12, 16), rng.randrange(2, 6)
        for i in range(n):
            grid[y][x + i] = 7 if i == n // 2 else 5
    return [t for row in grid for t in row]


SCREEN = """
OPENCRAFTERS GRAPHICS CARD

80 X 60 CHARACTERS, 4800 BYTES OF TEXT MEMORY

READY.
> LIST PLANETS
  MERCURY   VENUS     EARTH     MARS
  JUPITER   SATURN    URANUS    NEPTUNE

> PRINT (6 * 7) + [1 / 2]
  42.5

> _
""".strip("\n").split("\n")


def text_screen(rng):
    """80x60 character codes: a screen from an imaginary computer, and random characters below."""
    lines = SCREEN + [""] * 10 + ["ALL CHARACTERS:", "".join(map(chr, range(32, 96)))]
    lines += [""] * (52 - len(lines)) + ["".join(chr(rng.randrange(32, 127)) for _ in range(80)) for _ in range(8)]
    return [ord(c) for line in lines for c in line.ljust(80)[:80]]
