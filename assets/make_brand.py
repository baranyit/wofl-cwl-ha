"""Render the brand PNGs (a three-blade fan in a red disc) without third-party packages.

Usage: python assets/make_brand.py  → custom_components/wolf_cwl/brand/{icon,logo}{,@2x}.png
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

RED = (204, 0, 0)
WHITE = (255, 255, 255)
SS = 4  # supersampling per axis


def _inside(x: float, y: float) -> tuple[int, int, int] | None:
    """Colour at a point of the unit square (centre 0.5, 0.5), or None for transparent."""
    dx, dy = x - 0.5, y - 0.5
    r = math.hypot(dx, dy)
    if r > 0.48:
        return None
    if r < 0.07:
        return WHITE
    angle = math.atan2(dy, dx)
    for blade in range(3):
        # each blade: a curved petal, swept backwards with the radius
        centre = blade * 2 * math.pi / 3 + 1.6 * r
        diff = (angle - centre + math.pi) % (2 * math.pi) - math.pi
        width = 0.55 * math.sin(math.pi * min(r / 0.40, 1.0))
        if 0.07 <= r <= 0.40 and abs(diff) < width:
            return WHITE
    if 0.43 <= r <= 0.45:
        return WHITE
    return RED


def render(size: int) -> bytes:
    rows = []
    for py in range(size):
        row = bytearray([0])
        for px in range(size):
            acc = [0, 0, 0, 0]
            for sy in range(SS):
                for sx in range(SS):
                    colour = _inside((px + (sx + 0.5) / SS) / size, (py + (sy + 0.5) / SS) / size)
                    if colour is not None:
                        acc[0] += colour[0]
                        acc[1] += colour[1]
                        acc[2] += colour[2]
                        acc[3] += 255
            n = SS * SS
            covered = acc[3] // 255
            if covered:
                row += bytes([acc[0] // covered, acc[1] // covered, acc[2] // covered, acc[3] // n])
            else:
                row += bytes(4)
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
        + chunk(b"IEND", b"")
    )


def main() -> None:
    out = Path(__file__).resolve().parents[1] / "custom_components" / "wolf_cwl" / "brand"
    out.mkdir(parents=True, exist_ok=True)
    for name, size in (("icon", 256), ("logo", 256)):
        (out / f"{name}.png").write_bytes(render(size))
        (out / f"{name}@2x.png").write_bytes(render(size * 2))


if __name__ == "__main__":
    main()
