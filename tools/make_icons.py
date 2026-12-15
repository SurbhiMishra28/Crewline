"""Generates the PWA icons with the standard library only:  python tools/make_icons.py"""
import math, struct, zlib, sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "static" / "icons"
HULL, BUOY, FOAM, LINE = (15, 43, 46), (244, 182, 63), (238, 243, 241), (111, 163, 150)


def seg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def render(S, scale):
    def P(x, y):  # unit coords -> pixels, scaled about the centre (maskable icons need a safe zone)
        return ((0.5 + (x - 0.5) * scale) * S, (0.5 + (y - 0.5) * scale) * S)
    top, kids = P(0.5, 0.30), [P(0.25, 0.70), P(0.5, 0.70), P(0.75, 0.70)]
    r_top, r_kid, w = 0.115 * S * scale, 0.075 * S * scale, 0.014 * S * scale
    raw = bytearray()
    for y in range(S):
        raw.append(0)
        for x in range(S):
            c = HULL
            for k in kids:
                a = max(0, min(1, w - seg(x + .5, y + .5, *top, *k) + .5))
                c = tuple(round(c[i] + (LINE[i] - c[i]) * a) for i in range(3))
            for (cx, cy), r, col in [(top, r_top, BUOY)] + [(k, r_kid, FOAM) for k in kids]:
                a = max(0, min(1, r - math.hypot(x + .5 - cx, y + .5 - cy) + .5))
                c = tuple(round(c[i] + (col[i] - c[i]) * a) for i in range(3))
            raw += bytes(c)
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", S, S, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, S, sc in [("icon-192.png", 192, 1.0), ("icon-512.png", 512, 1.0), ("maskable-512.png", 512, 0.72)]:
        (OUT / name).write_bytes(render(S, sc))
        print("wrote", name)
