"""Pictures in test results: PNGs for the web UI (OSC 7779) and small ones made of text for terminals."""

import base64
import json
import struct
import zlib

UNKNOWN = 0xFF00FF  # how pixels without a defined value are drawn


class Image:
    """pixels: 0xrrggbb row by row, or None where the simulator reported an unknown value."""

    def __init__(self, width, height, pixels):
        assert len(pixels) == width * height
        self.width, self.height, self.pixels = width, height, pixels

    def png(self):
        colors = sorted({UNKNOWN if p is None else p for p in self.pixels})
        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        rows = range(0, len(self.pixels), self.width)
        if len(colors) <= 256:
            index = {c: i for i, c in enumerate(colors)}
            index[None] = index.get(UNKNOWN, 0)
            raw = b"".join(b"\0" + bytes([index[p] for p in self.pixels[r:r + self.width]]) for r in rows)
            kind, palette = 3, chunk(b"PLTE", b"".join(c.to_bytes(3, "big") for c in colors))
        else:
            raw = b"".join(b"\0" + b"".join((UNKNOWN if p is None else p).to_bytes(3, "big") for p in self.pixels[r:r + self.width]) for r in rows)
            kind, palette = 2, b""
        header = struct.pack(">IIBBBBB", self.width, self.height, 8, kind, 0, 0, 0)
        return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + palette + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def osc_images(title, images):
    """images: [(label, Image)], shown next to each other by the web UI and ignored by terminals."""
    payload = {"title": title, "images": [
        {"label": label, "width": i.width, "height": i.height, "png": base64.b64encode(i.png()).decode()} for label, i in images]}
    return f"\x1b]7779;{base64.b64encode(json.dumps(payload).encode()).decode()}\x07"


def terminal_images(images, columns=40):
    """Small versions for terminals: every character shows two pixels, one above the other."""
    lines = ["  ".join(label.ljust(columns) for label, _ in images)]
    height = max(1, round(columns * images[0][1].height / images[0][1].width / 2))
    for row in range(height):
        parts = []
        for _, image in images:
            text = ""
            for column in range(columns):
                x = (2 * column + 1) * image.width // (2 * columns)
                top, bottom = (image.pixels[(4 * row + k) * image.height // (4 * height) * image.width + x] for k in (1, 3))
                fg, bg = (";".join(map(str, (UNKNOWN if p is None else p).to_bytes(3, "big"))) for p in (top, bottom))
                text += f"\033[38;2;{fg};48;2;{bg}m▀"
            parts.append(text + "\033[0m")
        lines.append("  ".join(parts))
    return "\n".join(lines)


def show(title, images):
    """Terminal version (hidden in the web UI by OSC 7778), then the web version."""
    return f"\x1b]7778;hide\x07{terminal_images(images)}\n\x1b]7778;show\x07{osc_images(title, images)}"


def difference(expected, actual):
    """The wrong pixels in red, on a dimmed copy of the expected picture."""
    dim = {}
    out = []
    for e, a in zip(expected.pixels, actual.pixels):
        if e is not None and e != a:
            out.append(0xFF3030)
        else:
            if e not in dim:
                dim[e] = 0 if e is None else (e >> 2) & 0x3F3F3F
            out.append(dim[e])
    return Image(expected.width, expected.height, out)
