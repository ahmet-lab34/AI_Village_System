"""Hollowmere world layout (pure Python, metres; X = east, Y = south, Z = up).

Shared by make_heightmap.py (outside Unreal) and the in-editor world scripts, so that
actors are placed on exactly the same ground height the landscape was built from.
"""
import math

SIZE = 1009            # landscape vertices per side (8x8 components, 63 quads, 2 sections)
HALF = (SIZE - 1) / 2  # 504 m
Z_PER_M = 128.0        # uint16 steps per metre at landscape Z scale 100

POIS = {  # name: (x, y, flat radius, blend radius)
    "Village": (-280, 180, 75, 105),
    "Farm": (0, 250, 60, 85),
    "Camp": (260, 80, 50, 75),
    "Junction": (-120, 0, 25, 40),
    "Ruins": (300, -320, 50, 70),
}
HILL = (300, -320, 50, 95, 15.0)  # x, y, top radius, base radius, height

RIVER_Y, RIVER_HALF, RIVER_BANK, RIVER_DEPTH, WATER_Z = -80.0, 6.0, 2.0, 4.0, -1.0
BRIDGE = (-120.0, -97.0, -63.0, 7.0)  # x, y0, y1, width

ROAD_W, ROAD_FLAT, ROAD_BLEND = 6.0, 7.0, 16.0
ROADS = {
    "VillageRoad": [(-262, 165), (-215, 110), (-165, 45), (-120, 0)],
    "FarmRoad": [(-10, 228), (-45, 130), (-90, 45), (-120, 0)],
    "BridgeRoad": [(-120, 0), (-120, -63)],
    "NorthRoad": [(-120, -97), (-120, -250)],
    "ForestRoad": [(-120, -250), (-20, -262), (90, -245), (190, -250)],
    "RuinsRamp": [(190, -250), (235, -280), (264, -298)],
    "CampRoad": [(-120, 0), (-10, 25), (120, 50), (215, 72)],
    "FieldPath": [(-212, 214), (-90, 240), (-30, 248)],
}
EDGE_START, EDGE_END, EDGE_HEIGHT = 400.0, 495.0, 32.0


def smooth(t):
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return t * t * (3 - 2 * t)


def hill(x, y):
    hx, hy, top, base, h = HILL
    d = math.hypot(x - hx, y - hy)
    return h * smooth((base - d) / (base - top))


def raw(x, y):
    n = (1.8 * math.sin(x / 61.0) * math.cos(y / 73.0)
         + 1.1 * math.sin((0.6 * x + y) / 43.0 + 0.7)
         + 0.5 * math.sin(x / 19.0 + 1.3) * math.sin(y / 23.0))
    e = max(abs(x), abs(y))
    rim = EDGE_HEIGHT * smooth((e - EDGE_START) / (EDGE_END - EDGE_START))
    return n + rim + hill(x, y)


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def road_segments():
    for name, pts in ROADS.items():
        for i in range(len(pts) - 1):
            yield name, pts[i], pts[i + 1]


def flatten_weight(x, y):
    w = 0.0
    for (px, py, fr, br) in POIS.values():
        d = math.hypot(x - px, y - py)
        if d < br:
            w = max(w, smooth((br - d) / (br - fr)))
    for _n, a, b in road_segments():
        d = seg_dist(x, y, a[0], a[1], b[0], b[1])
        if d < ROAD_BLEND:
            w = max(w, smooth((ROAD_BLEND - d) / (ROAD_BLEND - ROAD_FLAT)))
    d = abs(y - RIVER_Y)
    if d < 30:
        w = max(w, smooth((30 - d) / 18.0))
    return w


def carve_river(x, y, h):
    d = abs(y - RIVER_Y)
    if d < RIVER_HALF:
        return -RIVER_DEPTH
    if d < RIVER_HALF + RIVER_BANK:
        t = smooth((d - RIVER_HALF) / RIVER_BANK)
        return -RIVER_DEPTH + (h + RIVER_DEPTH) * t
    return h


def height(x, y):
    """Ground height in metres at world (x, y) metres — exact same math as the heightmap."""
    w = flatten_weight(x, y)
    h = raw(x, y) * (1 - w) + hill(x, y) * w
    return carve_river(x, y, h)


def height_cm(x_m, y_m):
    return height(x_m, y_m) * 100.0
