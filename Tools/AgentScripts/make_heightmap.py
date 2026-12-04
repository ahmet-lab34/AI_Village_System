"""Write the Hollowmere 1009x1009 16-bit grayscale heightmap PNG (standard library only).

usage: python make_heightmap.py <out.png>
Pixel (i, j) is world (x, y) = (-504 + i, -504 + j) metres. Value = 32768 + metres * 128.
Fast path: the flatten weight is rasterised per road segment / POI inside its bounding box,
which gives exactly the same numbers as hm_world.height() for every pixel.
"""
import math
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hm_world as W  # noqa: E402

N = W.SIZE
HALF = W.HALF


def main(out):
    wgt = [0.0] * (N * N)

    def stamp(x0, y0, x1, y1, fn):
        i0, i1 = max(0, int(x0 + HALF) - 1), min(N - 1, int(x1 + HALF) + 1)
        j0, j1 = max(0, int(y0 + HALF) - 1), min(N - 1, int(y1 + HALF) + 1)
        for j in range(j0, j1 + 1):
            y = j - HALF
            row = j * N
            for i in range(i0, i1 + 1):
                v = fn(i - HALF, y)
                if v > wgt[row + i]:
                    wgt[row + i] = v

    for (px, py, fr, br) in W.POIS.values():
        stamp(px - br, py - br, px + br, py + br,
              lambda x, y, px=px, py=py, fr=fr, br=br:
              W.smooth((br - math.hypot(x - px, y - py)) / (br - fr)) if math.hypot(x - px, y - py) < br else 0.0)
    for _n, a, b in W.road_segments():
        B = W.ROAD_BLEND
        stamp(min(a[0], b[0]) - B, min(a[1], b[1]) - B, max(a[0], b[0]) + B, max(a[1], b[1]) + B,
              lambda x, y, a=a, b=b: (lambda d: W.smooth((W.ROAD_BLEND - d) / (W.ROAD_BLEND - W.ROAD_FLAT))
                                      if d < W.ROAD_BLEND else 0.0)(W.seg_dist(x, y, a[0], a[1], b[0], b[1])))
    stamp(-HALF, W.RIVER_Y - 30, HALF, W.RIVER_Y + 30,
          lambda x, y: W.smooth((30 - abs(y - W.RIVER_Y)) / 18.0) if abs(y - W.RIVER_Y) < 30 else 0.0)

    raw_rows = bytearray()
    lo, hi = 1e9, -1e9
    for j in range(N):
        y = j - HALF
        raw_rows.append(0)
        row = j * N
        for i in range(N):
            x = i - HALF
            w = wgt[row + i]
            hl = W.hill(x, y)
            h = W.raw(x, y) * (1 - w) + hl * w
            h = W.carve_river(x, y, h)
            lo, hi = min(lo, h), max(hi, h)
            v = int(round(32768 + h * W.Z_PER_M))
            raw_rows += struct.pack(">H", max(0, min(65535, v)))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", N, N, 16, 0, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress(bytes(raw_rows), 6)) + chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f:
        f.write(data)
    print("heightmap", out, "range m:", round(lo, 2), round(hi, 2))
    # spot checks against the direct function
    for (x, y) in [(-280, 180), (0, 250), (300, -320), (-120, -80), (60, -255), (-400, -300)]:
        i, j = int(x + HALF), int(y + HALF)
        print("  check", (x, y), "direct", round(W.height(x, y), 3))


if __name__ == "__main__":
    main(sys.argv[1])
