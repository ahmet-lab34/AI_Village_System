"""Layer 2e - forest, groves, bushes and rocks as foliage instances (deterministic). Steps: types trees small."""
import importlib
import math
import random
import sys

AGENT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)
import unreal  # noqa: E402
import hm_world as W  # noqa: E402
importlib.reload(W)

FS = unreal.FoliageService
FT = "/Game/Hollowmere/Foliage"
MESH = "/Game/Hollowmere/Meshes/"
KEEP_OUT = [  # (x, y, radius) metres
    (300, -320, 48), (260, 80, 38), (41.9, -261.5, 30), (-120, -80, 20), (-280, 180, 100), (0, 250, 80),
    (-120, 0, 35),
]


def free(x, y, road_gap):
    if abs(y - W.RIVER_Y) < 14:
        return False
    for (kx, ky, r) in KEEP_OUT:
        if (x - kx) ** 2 + (y - ky) ** 2 < r * r:
            return False
    for _n, a, b in W.road_segments():
        if W.seg_dist(x, y, a[0], a[1], b[0], b[1]) < road_gap:
            return False
    return abs(x) < 440 and abs(y) < 440  # stay inside the map-edge blocking volumes at 452 m


def ft_path(name):
    return "{}/FT_{}".format(FT, name)


def step_types():
    unreal.EditorAssetLibrary.make_directory(FT)
    for name, lo, hi, cull in (("Pine", 0.8, 1.25, 40000.0), ("Oak", 0.8, 1.2, 40000.0),
                               ("Bush", 0.7, 1.3, 9000.0), ("Rock", 0.6, 1.6, 12000.0)):
        if unreal.EditorAssetLibrary.does_asset_exist(ft_path(name)):
            continue
        r = FS.create_foliage_type(MESH + "SM_" + name, FT, "FT_" + name, lo, hi, False, 0.0, 40.0, cull)
        print("FT", name, r)


def add(name, pts, lo, hi):
    FS.remove_all_foliage_of_type(ft_path(name))
    if not pts:
        return
    locs = [unreal.Vector(x * 100, y * 100, W.height(x, y) * 100 + 200) for x, y in pts]
    r = FS.add_foliage_instances(ft_path(name), locs, lo, hi, False, True, True)
    print(name, "requested", len(pts), "->", getattr(r, "instances_added", r))


def step_trees():
    rnd = random.Random(1234)
    pines, oaks = [], []
    step = 10.0
    y = -470.0
    while y < 470:
        x = -470.0
        while x < 470:
            px, py = x + rnd.uniform(-4, 4), y + rnd.uniform(-4, 4)
            e = max(abs(px), abs(py))
            north = py < -100
            p = 0.62 if north else (0.45 if e > 380 else 0.05)
            if rnd.random() < p and free(px, py, 11.0):
                (oaks if (rnd.random() < (0.2 if north else 0.6)) else pines).append((px, py))
            x += step
        y += step
    add("Pine", pines, 0.8, 1.25)
    add("Oak", oaks, 0.8, 1.2)


def step_small():
    rnd = random.Random(99)
    bushes, rocks = [], []
    while len(bushes) < 500:
        x, y = rnd.uniform(-460, 460), rnd.uniform(-460, 460)
        if free(x, y, 7.0):
            bushes.append((x, y))
    while len(rocks) < 140:
        x, y = rnd.uniform(-460, 460), rnd.uniform(-460, 460)
        if free(x, y, 9.0):
            rocks.append((x, y))
    add("Bush", bushes, 0.7, 1.3)
    add("Rock", rocks, 0.6, 1.6)


STEPS = {"types": step_types, "trees": step_trees, "small": step_small}


def main():
    for s in (globals().get("HM_STEPS") or []):
        STEPS[s]()
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()


main()
