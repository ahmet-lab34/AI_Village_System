"""Paint the 9 shop item icons (128x128 RGBA PNG) with the standard library only.

Run outside Unreal:  python make_icons.py <out_dir>
Shapes are anti-aliased by 4x4 supersampling. No external packages, no downloads.
"""
import math
import os
import struct
import sys
import zlib

W = H = 128
SS = 4  # supersampling per axis


def new_canvas():
    return [[0.0, 0.0, 0.0, 0.0] for _ in range(W * H)]


def blend(px, rgb, a):
    """Source-over blend of colour rgb (0..1) with coverage*alpha a into px."""
    if a <= 0:
        return
    da = px[3]
    out_a = a + da * (1 - a)
    if out_a <= 0:
        return
    for i in range(3):
        px[i] = (rgb[i] * a + px[i] * da * (1 - a)) / out_a
    px[3] = out_a


def fill(cv, inside, bbox, rgb, alpha=1.0, shade=None):
    """inside(x, y) -> bool in pixel units; bbox = (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = [int(v) for v in (max(0, bbox[0] - 1), max(0, bbox[1] - 1),
                                        min(W, bbox[2] + 2), min(H, bbox[3] + 2))]
    step = 1.0 / SS
    for py in range(y0, y1):
        for px_ in range(x0, x1):
            hits = 0
            for sy in range(SS):
                for sx in range(SS):
                    if inside(px_ + (sx + 0.5) * step, py + (sy + 0.5) * step):
                        hits += 1
            if hits:
                col = shade(px_ + 0.5, py + 0.5) if shade else rgb
                blend(cv[py * W + px_], col, alpha * hits / (SS * SS))


def circle(cv, cx, cy, r, rgb, alpha=1.0, shade=None):
    fill(cv, lambda x, y: (x - cx) ** 2 + (y - cy) ** 2 <= r * r, (cx - r, cy - r, cx + r, cy + r), rgb, alpha, shade)


def ellipse(cv, cx, cy, rx, ry, rgb, angle=0.0, alpha=1.0, shade=None):
    ca, sa = math.cos(-angle), math.sin(-angle)

    def ins(x, y):
        dx, dy = x - cx, y - cy
        u, v = dx * ca - dy * sa, dx * sa + dy * ca
        return (u / rx) ** 2 + (v / ry) ** 2 <= 1.0
    m = max(rx, ry)
    fill(cv, ins, (cx - m, cy - m, cx + m, cy + m), rgb, alpha, shade)


def rrect(cv, x0, y0, x1, y1, rad, rgb, alpha=1.0, shade=None):
    def ins(x, y):
        if x < x0 or x > x1 or y < y0 or y > y1:
            return False
        cx = min(max(x, x0 + rad), x1 - rad)
        cy = min(max(y, y0 + rad), y1 - rad)
        return (x - cx) ** 2 + (y - cy) ** 2 <= rad * rad
    fill(cv, ins, (x0, y0, x1, y1), rgb, alpha, shade)


def poly(cv, pts, rgb, alpha=1.0):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]

    def ins(x, y):
        c = False
        j = len(pts) - 1
        for i in range(len(pts)):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-9) + xi:
                c = not c
            j = i
        return c
    fill(cv, ins, (min(xs), min(ys), max(xs), max(ys)), rgb, alpha)


def line(cv, x0, y0, x1, y1, w, rgb, alpha=1.0):
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * w / 2, dx / ln * w / 2
    poly(cv, [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], rgb, alpha)


def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def tile(cv, accent):
    """Shared background: dark parchment tile with an accent rim."""
    rrect(cv, 4, 4, 124, 124, 18, hexc(accent))
    rrect(cv, 8, 8, 120, 120, 15, hexc("2a2420"))
    top, bot = hexc("4a3f35"), hexc("231d19")
    rrect(cv, 10, 10, 118, 118, 13, top,
          shade=lambda x, y: tuple(top[i] + (bot[i] - top[i]) * (y - 10) / 108.0 for i in range(3)))


def write_png(cv, path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            r, g, b, a = cv[y * W + x]
            raw += bytes((int(min(1, r) * 255 + 0.5), int(min(1, g) * 255 + 0.5),
                          int(min(1, b) * 255 + 0.5), int(min(1, a) * 255 + 0.5)))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)


# ------------------------------------------------------------------ the 9 items
def bread(cv):
    tile(cv, "c08a3e")
    ellipse(cv, 64, 70, 44, 26, hexc("6b3d14"))
    ellipse(cv, 64, 64, 42, 26, hexc("c98a3c"))
    ellipse(cv, 60, 58, 30, 14, hexc("e0aa5e"), alpha=0.8)
    for i in (-18, 0, 18):
        line(cv, 64 + i - 6, 52, 64 + i + 6, 72, 4, hexc("8a5420"))


def apple(cv):
    tile(cv, "c0392b")
    circle(cv, 52, 72, 30, hexc("b3221a"))
    circle(cv, 76, 72, 30, hexc("c62d22"))
    circle(cv, 56, 62, 12, hexc("e8695c"), alpha=0.7)
    line(cv, 64, 46, 68, 30, 5, hexc("5a3a1a"))
    ellipse(cv, 80, 34, 14, 7, hexc("4f9a3a"), angle=-0.5)


def potion(cv):
    tile(cv, "d94f6b")
    rrect(cv, 54, 22, 74, 50, 4, hexc("cfd8dc"), alpha=0.9)
    rrect(cv, 52, 16, 76, 26, 4, hexc("8d6e63"))
    circle(cv, 64, 78, 32, hexc("dfe6e9"), alpha=0.55)
    circle(cv, 64, 82, 27, hexc("c2185b"))
    circle(cv, 54, 70, 8, hexc("ff80ab"), alpha=0.8)
    rrect(cv, 58, 78, 70, 92, 2, hexc("ffffff"))
    rrect(cv, 52, 82, 76, 88, 2, hexc("ffffff"))


def bandage(cv):
    tile(cv, "e0d6c3")
    line(cv, 26, 96, 100, 30, 30, hexc("efe6d4"))
    line(cv, 26, 96, 100, 30, 30, hexc("d7c9ad"), alpha=0.25)
    rrect(cv, 50, 50, 78, 78, 6, hexc("f6efe0"))
    for k in range(4):
        circle(cv, 58 + (k % 2) * 12, 58 + (k // 2) * 12, 2.5, hexc("b8a888"))


def torch(cv):
    tile(cv, "f39c12")
    line(cv, 44, 110, 70, 52, 10, hexc("6d4c2f"))
    rrect(cv, 60, 46, 82, 60, 3, hexc("4e342e"))
    ellipse(cv, 74, 34, 16, 24, hexc("e65100"))
    ellipse(cv, 74, 38, 10, 16, hexc("ffb300"))
    ellipse(cv, 74, 42, 5, 9, hexc("fff3c4"))


def arrows(cv):
    tile(cv, "95a5a6")
    for off in (-14, 0, 14):
        line(cv, 28 + off, 100, 92 + off, 36, 4, hexc("8d6e63"))
        poly(cv, [(92 + off, 26), (102 + off, 46), (84 + off, 44)], hexc("b0bec5"))
        poly(cv, [(28 + off, 100), (22 + off, 90), (34 + off, 94)], hexc("e74c3c"))


def whetstone(cv):
    tile(cv, "7f8c8d")
    poly(cv, [(22, 80), (90, 40), (108, 56), (40, 96)], hexc("5d6d7e"))
    poly(cv, [(22, 80), (90, 40), (94, 46), (26, 86)], hexc("aab7b8"))
    line(cv, 40, 82, 92, 52, 2, hexc("d5dbdb"), alpha=0.7)


def oil(cv):
    tile(cv, "27ae60")
    rrect(cv, 40, 46, 88, 108, 10, hexc("1e8449"))
    rrect(cv, 44, 66, 84, 104, 8, hexc("f4d03f"), alpha=0.85)
    rrect(cv, 56, 26, 72, 48, 3, hexc("1e8449"))
    rrect(cv, 54, 20, 74, 28, 3, hexc("6e2c00"))
    rrect(cv, 48, 56, 56, 96, 3, hexc("ffffff"), alpha=0.25)


def ember(cv):
    tile(cv, "ff5722")
    for r, a in ((44, 0.15), (38, 0.25), (32, 0.4)):
        circle(cv, 64, 64, r, hexc("ff7043"), alpha=a)
    hot, cool = hexc("fff176"), hexc("d84315")
    circle(cv, 64, 64, 26, hot,
           shade=lambda x, y: tuple(hot[i] + (cool[i] - hot[i]) * min(1.0, math.hypot(x - 58, y - 58) / 30.0)
                                    for i in range(3)))
    for k in range(6):
        a0 = k * math.pi / 3
        line(cv, 64 + math.cos(a0) * 34, 64 + math.sin(a0) * 34, 64 + math.cos(a0) * 42, 64 + math.sin(a0) * 42,
             4, hexc("3e2723"))


ICONS = {
    "T_Icon_Bread": bread, "T_Icon_Apple": apple, "T_Icon_Potion": potion, "T_Icon_Bandage": bandage,
    "T_Icon_Torch": torch, "T_Icon_Arrows": arrows, "T_Icon_Whetstone": whetstone, "T_Icon_Oil": oil,
    "T_Icon_Ember": ember,
}

if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for name, fn in ICONS.items():
        cv = new_canvas()
        fn(cv)
        write_png(cv, os.path.join(out, name + ".png"))
        print("wrote", name)
