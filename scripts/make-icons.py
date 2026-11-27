"""Jana ikon MIM dashboard PNG/ICO tanpa dependency luar."""

import os
import struct
import zlib

BG = (11, 18, 32)
PANEL = (17, 24, 39)
FG = (255, 255, 255)
BLUE = (96, 165, 250)
GREEN = (110, 231, 183)
GOLD = (252, 211, 77)

GLYPHS = {
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
}


def _chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))


def _inside_rounded(x, y, size, radius):
    cx = max(radius, min(x, size - radius))
    cy = max(radius, min(y, size - radius))
    dx = x - cx
    dy = y - cy
    return dx * dx + dy * dy <= radius * radius


def _set(rows, x, y, size, color, maskable, radius):
    if x < 0 or y < 0 or x >= size or y >= size:
        return
    if not maskable and not _inside_rounded(x, y, size, radius):
        return
    i = 1 + x * 4
    rows[y][i:i + 4] = bytes(color + (255,))


def _rect(rows, x0, y0, width, height, size, color, maskable, radius):
    for y in range(y0, min(y0 + height, size)):
        for x in range(x0, min(x0 + width, size)):
            _set(rows, x, y, size, color, maskable, radius)


def _png_bytes(size, maskable=False):
    radius = size * 0.22
    inner = size * 0.86
    rows = []
    for y in range(size):
        row = bytearray(b"\x00")
        for x in range(size):
            if not maskable and not _inside_rounded(x, y, size, radius):
                row.extend(b"\x00\x00\x00\x00")
            elif _inside_rounded(x, y, size, inner * 0.18):
                row.extend(bytes(PANEL + (255,)))
            else:
                row.extend(bytes(BG + (255,)))
        rows.append(row)

    scale = max(1, int(size * 0.032))
    total_width = 17 * scale
    start_x = (size - total_width) // 2
    start_y = int(size * 0.22)
    for index, char in enumerate("MIM"):
        glyph = GLYPHS[char]
        x0 = start_x + index * 6 * scale
        for gy, bits in enumerate(glyph):
            for gx, bit in enumerate(bits):
                if bit == "1":
                    _rect(rows, x0 + gx * scale, start_y + gy * scale,
                          scale, scale, size, FG, maskable, radius)

    bar_w = max(2, int(size * 0.085))
    gap = max(2, int(size * 0.045))
    bar_x = (size - (3 * bar_w + 2 * gap)) // 2
    base_y = int(size * 0.80)
    heights = [int(size * 0.14), int(size * 0.22), int(size * 0.18)]
    colors = [BLUE, GREEN, GOLD]
    for i in range(3):
        _rect(rows, bar_x + i * (bar_w + gap), base_y - heights[i],
              bar_w, heights[i], size, colors[i], maskable, radius)
    _rect(rows, int(size * 0.18), int(size * 0.86),
          int(size * 0.64), max(2, int(size * 0.014)),
          size, BLUE, maskable, radius)

    raw = b"".join(rows)
    return (b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(raw, 9))
            + _chunk(b"IEND", b""))


def _write_png(path, size, maskable=False):
    with open(path, "wb") as fh:
        fh.write(_png_bytes(size, maskable))


def _ico_bytes(sizes):
    entries = [(size, _png_bytes(size)) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    directory = b""
    images = b""
    for size, png in entries:
        width = 0 if size == 256 else size
        height = 0 if size == 256 else size
        directory += struct.pack("<BBBBHHII", width, height, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        images += png
    return header + directory + images


def main():
    static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
    for size in (192, 512):
        _write_png(os.path.join(static_dir, f"icon-{size}.png"), size)
        _write_png(os.path.join(static_dir, f"icon-maskable-{size}.png"), size, True)
    _write_png(os.path.join(static_dir, "icon-256.png"), 256)
    with open(os.path.join(static_dir, "icon.ico"), "wb") as fh:
        fh.write(_ico_bytes((16, 32, 48, 64, 256)))


if __name__ == "__main__":
    main()
