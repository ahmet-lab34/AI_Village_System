"""Layer 2d - place the Hollowmere world into L_Hollowmere (metres in, centimetres out).
Steps (HM_STEPS): env roads river village farm camp forest ruins cover. Each step first deletes the
actors in its own outliner folder, so every step can be re-run on its own."""
import importlib
import math
import sys

AGENT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)
import unreal  # noqa: E402
import hm_world as W  # noqa: E402
importlib.reload(W)

MAT = "/Game/Hollowmere/Materials/"
WORLD = "/Game/Hollowmere/World/"
SHAPES = {"Cube": "/Engine/BasicShapes/Cube", "Cylinder": "/Engine/BasicShapes/Cylinder",
          "Sphere": "/Engine/BasicShapes/Sphere", "Cone": "/Engine/BasicShapes/Cone",
          "Plane": "/Engine/BasicShapes/Plane"}


# ----------------------------------------------------------------------------- helpers
def sub():
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def load(p):
    return unreal.EditorAssetLibrary.load_asset(p)


def clear(folder):
    n = 0
    for a in sub().get_all_level_actors():
        if str(a.get_folder_path()).startswith(folder):
            sub().destroy_actor(a)
            n += 1
    return n


def V(x, y, z):
    return unreal.Vector(x * 100.0, y * 100.0, z * 100.0)


def R(yaw=0.0, pitch=0.0, roll=0.0):
    return unreal.Rotator(roll=roll, pitch=pitch, yaw=yaw)


def gz(x, y):
    return W.height(x, y)


def tag(a, label, folder, tags=()):
    a.set_actor_label(label)
    a.set_folder_path(folder)
    if tags:
        a.tags = [unreal.Name(t) for t in tags]
    return a


def shape(label, folder, c, size, yaw=0.0, pitch=0.0, roll=0.0, mat="MI_Stone", mesh="Cube", collide=True, tags=()):
    """c = centre (m), size = (x, y, z) in metres for the 1 m engine basic shapes."""
    a = sub().spawn_actor_from_object(load(SHAPES.get(mesh, mesh)), V(*c), R(yaw, pitch, roll))
    a.set_actor_scale3d(unreal.Vector(*size))
    smc = a.static_mesh_component
    smc.set_material(0, load(MAT + mat))
    if not collide:
        smc.set_collision_profile_name("NoCollision")
        smc.set_editor_property("can_ever_affect_navigation", False)
    return tag(a, label, folder, tags)


def actor(cls, label, folder, c, yaw=0.0, scale=None):
    a = sub().spawn_actor_from_class(cls, V(*c), R(yaw))
    if scale:
        a.set_actor_scale3d(unreal.Vector(*scale))
    return tag(a, label, folder)


def bp_class(name):
    return load(WORLD + name).generated_class()


def spot(label, x, y, z_off=0.0, yaw=0.0, folder="Spots"):
    return actor(unreal.TargetPoint, label, folder, (x, y, gz(x, y) + 0.9 + z_off), yaw)


def lw(cx, cy, yaw, lx, ly):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return cx + lx * c - ly * s, cy + lx * s + ly * c


def face(cx, cy, tx, ty):
    return math.degrees(math.atan2(ty - cy, tx - cx))


def building(label, folder, cx, cy, yaw, w=8.0, d=6.0, h=3.2, wall="MI_Plaster", roof="MI_Roof", door=1.8):
    """Hollow house: front (local +X) has a door gap. Returns door point (outside) in world metres."""
    z0 = gz(cx, cy)
    t = 0.3

    def part(name, lx, ly, lz, sx, sy, sz, mat, pitch=0.0, collide=True):
        x, y = lw(cx, cy, yaw, lx, ly)
        shape("{}_{}".format(label, name), folder, (x, y, z0 + lz), (sx, sy, sz), yaw=yaw, pitch=pitch, mat=mat,
              collide=collide)
    part("Back", -d / 2, 0, h / 2, t, w, h, wall)
    part("Left", 0, -w / 2, h / 2, d, t, h, wall)
    part("Right", 0, w / 2, h / 2, d, t, h, wall)
    seg = (w - door) / 2
    part("FrontL", d / 2, -(door / 2 + seg / 2), h / 2, t, seg, h, wall)
    part("FrontR", d / 2, door / 2 + seg / 2, h / 2, t, seg, h, wall)
    part("Lintel", d / 2, 0, (2.4 + h) / 2, t, door, h - 2.4, wall)
    a = math.radians(32)
    slab = d / 2 / math.cos(a) + 0.5
    part("RoofF", d / 4, 0, h + d / 4 * math.tan(a), slab, w + 0.6, 0.22, roof, pitch=-32)
    part("RoofB", -d / 4, 0, h + d / 4 * math.tan(a), slab, w + 0.6, 0.22, roof, pitch=32)
    part("Floor", 0, 0, 0.05, d - 2 * t, w - 2 * t, 0.1, "MI_Wood")
    return lw(cx, cy, yaw, d / 2 + 1.6, 0)


def lamp(label, x, y, folder="World/Lamps"):
    return actor(bp_class("BP_Lamp"), label, folder, (x, y, gz(x, y)))


def no_stand(label, x, y, folder="Nav/NoStand"):
    return actor(bp_class("BP_NoStandZone"), label, folder, (x, y, gz(x, y) + 1.0))


# ----------------------------------------------------------------------------- steps
def step_env():
    clear("World/Env")
    clear("Nav/Bounds")
    sun = actor(unreal.DirectionalLight, "Sun", "World/Env", (0, 0, 50))
    moon = actor(unreal.DirectionalLight, "Moon", "World/Env", (0, 0, 52))
    for a, idx, inten, col in ((sun, 0, 10.0, unreal.Color(r=255, g=244, b=230, a=255)),
                               (moon, 1, 0.5, unreal.Color(r=150, g=170, b=255, a=255))):
        a.root_component.set_mobility(unreal.ComponentMobility.MOVABLE)
        lc = a.get_component_by_class(unreal.DirectionalLightComponent)
        lc.set_editor_property("atmosphere_sun_light", True)
        lc.set_editor_property("atmosphere_sun_light_index", idx)
        lc.set_editor_property("intensity", inten)
        lc.set_editor_property("light_color", col)
        if idx == 1:
            lc.set_editor_property("cast_shadows", False)
    actor(unreal.SkyAtmosphere, "SkyAtmosphere", "World/Env", (0, 0, 0))
    sl = actor(unreal.SkyLight, "SkyLight", "World/Env", (0, 0, 10))
    sl.root_component.set_mobility(unreal.ComponentMobility.MOVABLE)
    slc = sl.get_component_by_class(unreal.SkyLightComponent)
    slc.set_editor_property("real_time_capture", True)
    fog = actor(unreal.ExponentialHeightFog, "HeightFog", "World/Env", (0, 0, 0))
    fc = fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
    fc.set_editor_property("fog_density", 0.012)
    fc.set_editor_property("fog_height_falloff", 0.15)
    ppv = actor(unreal.PostProcessVolume, "PP_Exposure", "World/Env", (0, 0, 0))
    ppv.set_editor_property("unbound", True)
    st = ppv.get_editor_property("settings")
    for k, v in (("auto_exposure_min_brightness", 0.5), ("auto_exposure_max_brightness", 11.0),
                 ("auto_exposure_bias", 0.5)):
        st.set_editor_property("override_" + k, True)
        st.set_editor_property(k, v)
    ppv.set_editor_property("settings", st)
    tod = actor(load("/Game/Hollowmere/Core/BP_TimeOfDay").generated_class(), "TimeOfDay", "World/Env", (0, 0, 2))
    tod.set_editor_property("SunActor", sun)
    tod.set_editor_property("MoonActor", moon)
    # navigation bounds + map edges
    actor(unreal.NavMeshBoundsVolume, "NavBounds_Valley", "Nav/Bounds", (0, 0, 10), scale=(505, 505, 60))
    for i, (x, y, sx, sy) in enumerate(((452, 0, 1, 470), (-452, 0, 1, 470), (0, 452, 470, 1), (0, -452, 470, 1))):
        actor(unreal.BlockingVolume, "MapEdge_{}".format(i), "World/Env", (x, y, 30), scale=(sx, sy, 50))
    ps = actor(unreal.PlayerStart, "PlayerStart", "World/Env", (-226, 126, gz(-226, 126) + 1.0), yaw=135)
    print("env ok; player start", ps.get_actor_location())


def step_roads():
    print("cleared", clear("World/Roads"))
    cls = bp_class("BP_RoadSegment")
    n = 0
    for name, pts in W.ROADS.items():
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            L = math.hypot(bx - ax, by - ay)
            k = max(1, int(math.ceil(L / 8.0)))
            for j in range(k):
                x0, y0 = ax + (bx - ax) * j / k, ay + (by - ay) * j / k
                x1, y1 = ax + (bx - ax) * (j + 1) / k, ay + (by - ay) * (j + 1) / k
                l = math.hypot(x1 - x0, y1 - y0)
                z0, z1 = gz(x0, y0), gz(x1, y1)
                pitch = math.degrees(math.atan2(z1 - z0, l))
                a = sub().spawn_actor_from_class(cls, V((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2 - 0.15),
                                                 R(face(x0, y0, x1, y1), pitch))
                a.set_actor_scale3d(unreal.Vector(l + 0.8, W.ROAD_W, 0.4))
                tag(a, "Road_{}_{:03d}".format(name, n), "World/Roads/" + name)
                n += 1
    print("road pieces:", n)


def step_river():
    clear("World/River")
    clear("Nav/River")
    shape("RiverWater", "World/River", (0, W.RIVER_Y, W.WATER_Z), (1010, 17, 1), mat="MI_Water", mesh="Plane",
          collide=False)
    nm = actor(unreal.NavModifierVolume, "Nav_RiverNull", "Nav/River", (0, W.RIVER_Y, -3.0), scale=(505, 8, 2.4))
    nm.set_editor_property("area_class", unreal.NavArea_Null.static_class())
    bx, y0, y1, bw = W.BRIDGE
    gap = bw / 2 + 0.6
    for side, y in (("S", W.RIVER_Y + W.RIVER_HALF + 1.2), ("N", W.RIVER_Y - W.RIVER_HALF - 1.2)):
        west_len, east_len = (bx - gap) + 504, 504 - (bx + gap)
        actor(unreal.BlockingVolume, "Bank_{}_W".format(side), "World/River",
              ((-504 + bx - gap) / 2, y, 1.0), scale=(west_len / 2, 0.3, 2.5))
        actor(unreal.BlockingVolume, "Bank_{}_E".format(side), "World/River",
              ((bx + gap + 504) / 2, y, 1.0), scale=(east_len / 2, 0.3, 2.5))
    length = y1 - y0
    shape("Bridge_Deck", "World/River", (bx, (y0 + y1) / 2, 0.15), (bw, length, 0.4), mat="MI_Wood")
    for s in (-1, 1):
        shape("Bridge_Rail_{}".format(s), "World/River", (bx + s * (bw / 2 - 0.15), (y0 + y1) / 2, 0.95),
              (0.25, length, 1.2), mat="MI_Wood")
        for k in range(6):
            y = y0 + 2 + k * (length - 4) / 5
            shape("Bridge_Post_{}_{}".format(s, k), "World/River", (bx + s * (bw / 2 - 0.15), y, -1.2),
                  (0.5, 0.5, 4.0), mat="MI_DarkStone")
    for k, y in enumerate((-95.0, -88.0, -80.0, -72.0, -65.0)):
        no_stand("NoStand_Bridge_{}".format(k), bx, y, folder="Nav/River")
    lamp("Lamp_BridgeS", bx + 4.5, y1 + 2.0, folder="World/River")
    lamp("Lamp_BridgeN", bx - 4.5, y0 - 2.0, folder="World/River")
    print("river + bridge ok")


VILLAGE_SQ = (-280.0, 180.0)
HOUSES = {  # villager: (x, y)
    "Tomas": (-318, 185), "Elsa": (-318, 210), "Bram": (-292, 222), "Lina": (-266, 224),
    "Oskar": (-238, 214), "Wren": (-300, 128), "Mira": (-246, 150),
}


def step_village():
    clear("World/Village")
    clear("Spots/Village")
    clear("Nav/NoStand/Village")
    clear("World/Lamps")
    sx, sy = VILLAGE_SQ
    for who, (x, y) in HOUSES.items():
        yaw = face(x, y, sx, sy)
        dx, dy = building("House_" + who, "World/Village/House_" + who, x, y, yaw)
        spot("Spot_Home_" + who, x, y, folder="Spots/Village")
        no_stand("NoStand_Door_" + who, dx, dy, folder="Nav/NoStand/Village")
    ix, iy = -312.0, 150.0
    iyaw = face(ix, iy, sx, sy)
    dx, dy = building("Inn", "World/Village/Inn", ix, iy, iyaw, w=14, d=10, h=4.0, roof="MI_DarkStone", door=2.4)
    no_stand("NoStand_Door_Inn", dx, dy, folder="Nav/NoStand/Village")
    spot("Spot_Inn", ix, iy, folder="Spots/Village")
    # Mira's stall: counter faces the square (local +X)
    cx, cy = -262.0, 172.0
    yaw = face(cx, cy, sx, sy)
    z0 = gz(cx, cy)

    def stall(name, lx, ly, lz, size, mat, pitch=0.0, collide=True):
        x, y = lw(cx, cy, yaw, lx, ly)
        shape("Stall_" + name, "World/Village/Stall", (x, y, z0 + lz), size, yaw=yaw, pitch=pitch, mat=mat,
              collide=collide)
    stall("Counter", 1.0, 0, 0.55, (1.0, 4.0, 1.1), "MI_Wood")
    for i, (lx, ly) in enumerate(((1.4, -2.2), (1.4, 2.2), (-1.6, -2.2), (-1.6, 2.2))):
        stall("Post{}".format(i), lx, ly, 1.4, (0.2, 0.2, 2.8), "MI_Wood")
    stall("Awning", -0.1, 0, 2.95, (3.6, 4.8, 0.15), "MI_Cloth", pitch=-8)
    stall("Back", -1.7, 0, 1.0, (0.2, 4.4, 2.0), "MI_Wood")
    mx, my = lw(cx, cy, yaw, -0.6, 0)
    spot("Spot_Shop_Mira", mx, my, yaw=yaw, folder="Spots/Village")
    px, py = lw(cx, cy, yaw, 2.6, 0)
    spot("Spot_Shop_Customer", px, py, yaw=yaw + 180, folder="Spots/Village")
    nx, ny = lw(cx, cy, yaw, 2.2, 0)
    no_stand("NoStand_Counter", nx, ny, folder="Nav/NoStand/Village")
    # smithy shed (anvils are Smart Objects, placed later)
    smx, smy = -250.0, 196.0
    syaw = face(smx, smy, sx, sy)
    for i, (lx, ly) in enumerate(((2.5, -3.5), (2.5, 3.5), (-2.5, -3.5), (-2.5, 3.5))):
        x, y = lw(smx, smy, syaw, lx, ly)
        shape("Smithy_Post{}".format(i), "World/Village/Smithy", (x, y, gz(x, y) + 1.6), (0.3, 0.3, 3.2), mat="MI_Wood")
    shape("Smithy_Roof", "World/Village/Smithy", (smx, smy, gz(smx, smy) + 3.3), (6.4, 8.4, 0.25), yaw=syaw,
          mat="MI_DarkStone")
    fx, fy = lw(smx, smy, syaw, -2.0, 0)
    shape("Smithy_Forge", "World/Village/Smithy", (fx, fy, gz(fx, fy) + 0.6), (1.6, 2.2, 1.2), yaw=syaw,
          mat="MI_DarkStone")
    spot("Spot_Smithy", smx, smy, folder="Spots/Village")
    for i, (x, y) in enumerate(((-265, 163), (-296, 164), (-297, 197), (-264, 198), (-240, 135), (-200, 88),
                                (-128, 8), (-150, 30))):
        lamp("Lamp_Village_{}".format(i), x, y)
    print("village ok")


def step_farm():
    clear("World/Farm")
    clear("Spots/Farm")
    for i, fx in enumerate((-22.0, 0.0, 22.0)):
        fy = 262.0
        shape("Field_{}_Soil".format(i), "World/Farm", (fx, fy, gz(fx, fy) + 0.1), (16, 10, 0.2), mat="MI_Soil")
        for r in range(5):
            shape("Field_{}_Row{}".format(i, r), "World/Farm", (fx, fy - 4 + r * 2, gz(fx, fy) + 0.35),
                  (15, 0.45, 0.35), mat="MI_Field", collide=False)
        spot("Spot_Field_{}".format(i), fx, fy, folder="Spots/Farm")
    building("Barn", "World/Farm/Barn", 12.0, 232.0, -90.0, w=12, d=9, h=4.2, wall="MI_Cloth", roof="MI_DarkStone",
             door=3.0)
    lamp("Lamp_Farm", 3.0, 236.0)
    print("farm ok")


CAMP = (260.0, 80.0)


def step_camp():
    clear("World/Camp")
    clear("Spots/Camp")
    cx, cy = CAMP
    z = gz(cx, cy)
    shape("Camp_FirePit", "World/Camp", (cx, cy, z + 0.15), (1.8, 1.8, 0.3), mat="MI_DarkStone", mesh="Cylinder")
    fire = actor(unreal.PointLight, "Camp_FireLight", "World/Camp", (cx, cy, z + 1.2))
    flc = fire.get_component_by_class(unreal.PointLightComponent)
    flc.set_editor_property("intensity", 6000.0)
    flc.set_editor_property("light_color", unreal.Color(r=255, g=140, b=60, a=255))
    flc.set_editor_property("attenuation_radius", 1800.0)
    for i, (x, y) in enumerate(((248, 70), (271, 65), (276, 93), (249, 95))):
        shape("Camp_Tent{}".format(i), "World/Camp", (x, y, gz(x, y) + 1.6), (5, 5, 3.2), mat="MI_Tent",
              mesh="Cone", tags=("Cover",))
    # palisade: tangential wall segments, open towards the road (west, 180 deg)
    for k in range(12):
        ang = k * 30.0
        if 150 <= ang <= 210:
            continue
        x = cx + 25 * math.cos(math.radians(ang))
        y = cy + 25 * math.sin(math.radians(ang))
        shape("Camp_Palisade{}".format(k), "World/Camp", (x, y, gz(x, y) + 1.1), (0.6, 6.0, 2.2), yaw=ang,
              mat="MI_Wood", tags=("Cover",))
    for i, (x, y) in enumerate(((252, 84), (267, 74), (262, 93), (244, 79), (283, 82), (256, 62))):
        shape("Camp_Crate{}a".format(i), "World/Camp", (x, y, gz(x, y) + 0.7), (1.4, 1.4, 1.4), yaw=i * 17,
              mat="MI_Wood", tags=("Cover",))
        shape("Camp_Crate{}b".format(i), "World/Camp", (x + 0.2, y + 0.1, gz(x, y) + 2.1), (1.3, 1.3, 1.4),
              yaw=i * 23, mat="MI_Wood", tags=("Cover",))
    # archer platform with a ramp (deck top at 3 m)
    px, py = 277.0, 70.0
    pz = gz(px, py)
    for i, (dx, dy) in enumerate(((-1.8, -1.8), (-1.8, 1.8), (1.8, -1.8), (1.8, 1.8))):
        shape("Camp_TowerPost{}".format(i), "World/Camp", (px + dx, py + dy, pz + 1.5), (0.35, 0.35, 3.0),
              mat="MI_Wood")
    shape("Camp_TowerDeck", "World/Camp", (px, py, pz + 2.85), (4.2, 4.2, 0.3), mat="MI_Wood")
    ang = 24.0
    rl = 3.0 / math.sin(math.radians(ang))
    rcx = px - 2.1 - rl * math.cos(math.radians(ang)) / 2
    shape("Camp_TowerRamp", "World/Camp", (rcx, py, pz + 1.45), (rl + 0.3, 2.0, 0.3), pitch=ang, mat="MI_Wood")
    spot("Spot_Camp_ArcherHome", px, py, z_off=3.0, folder="Spots/Camp")
    for i, (x, y) in enumerate(((246, 88), (270, 86), (266, 70), (250, 72), (282, 90))):
        spot("Spot_Camp_Patrol_{}".format(i + 1), x, y, folder="Spots/Camp")
    print("camp ok")


def road_frame():
    (ax, ay), (bx, by) = W.ROADS["ForestRoad"][1], W.ROADS["ForestRoad"][2]
    L = math.hypot(bx - ax, by - ay)
    d = ((bx - ax) / L, (by - ay) / L)
    n = (d[1], -d[0])  # points north (towards -Y)
    return (ax, ay), d, n, L


def step_forest():
    clear("World/Forest")
    clear("Spots/Forest")
    clear("Nav/Links")
    (ax, ay), d, n, L = road_frame()
    yaw = math.degrees(math.atan2(d[1], d[0]))
    t0 = 0.55 * L
    rx, ry = ax + d[0] * t0, ay + d[1] * t0
    wx, wy = rx + n[0] * 9.0, ry + n[1] * 9.0
    wl, wwid, top = 26.0, 3.0, 2.5
    gwall = gz(wx, wy)
    shape("OldWall", "World/Forest", (wx, wy, gwall + top - 1.75), (wl, wwid, 3.5), yaw=yaw, mat="MI_Stone",
          tags=("Wall",))
    ang = 22.0
    rl = top / math.sin(math.radians(ang))
    rh = rl * math.cos(math.radians(ang))
    ex, ey = wx - d[0] * wl / 2, wy - d[1] * wl / 2  # west end
    rcx, rcy = ex - d[0] * rh / 2, ey - d[1] * rh / 2
    shape("OldWall_Ramp", "World/Forest", (rcx, rcy, gwall + top / 2 - 0.1), (rl + 0.4, wwid, 0.3), yaw=yaw,
          pitch=ang, mat="MI_Stone")
    # one-way drop: from the wall top (near the road-side edge) down to the road side
    lx, ly = wx + d[0] * 7.0 - n[0] * 1.0, wy + d[1] * 7.0 - n[1] * 1.0
    gx, gy = wx + d[0] * 7.0 - n[0] * 3.6, wy + d[1] * 7.0 - n[1] * 3.6
    link = actor(unreal.NavLinkProxy, "OldWall_Drop", "Nav/Links", (lx, ly, gwall + top))
    nl = unreal.NavigationLink()
    nl.set_editor_property("left", unreal.Vector(0, 0, 0))
    nl.set_editor_property("right", V(gx - lx, gy - ly, gz(gx, gy) - (gwall + top)))
    nl.set_editor_property("direction", unreal.NavLinkDirection.LEFT_TO_RIGHT)
    link.set_editor_property("point_links", [nl])
    # road patrol B: ramp -> wall -> drop -> road -> back
    bx0, by0 = rcx - d[0] * (rh / 2 + 4), rcy - d[1] * (rh / 2 + 4)
    spot("Spot_PatrolB_1", bx0, by0, folder="Spots/Forest")
    spot("Spot_PatrolB_2", ex + d[0] * 2, ey + d[1] * 2, z_off=gwall + top - gz(ex, ey), folder="Spots/Forest")
    spot("Spot_PatrolB_3", wx + d[0] * 6.0, wy + d[1] * 6.0, z_off=gwall + top - gz(wx, wy), folder="Spots/Forest")
    spot("Spot_PatrolB_4", rx + d[0] * 9.0, ry + d[1] * 9.0, folder="Spots/Forest")
    # road patrol A, further east
    for i, (x, y) in enumerate(((100, -246), (150, -248), (188, -250), (150, -240))):
        spot("Spot_PatrolA_{}".format(i + 1), x, y, folder="Spots/Forest")
    for i, (x, y) in enumerate(((-118, -240), (0, -258), (120, -245))):
        lamp("Lamp_Forest_{}".format(i), x + 4, y + 4, folder="World/Forest")
    print("forest ok, wall at", round(wx, 1), round(wy, 1))


def step_ruins():
    clear("World/Ruins")
    clear("Spots/Ruins")
    hx, hy, _t, _b, hh = W.HILL
    for k in range(18):
        ang = 10 + k * 20.0
        if abs(ang - 150.0) < 1:
            continue  # gate opening towards the ramp
        x = hx + 30 * math.cos(math.radians(ang))
        y = hy + 30 * math.sin(math.radians(ang))
        shape("Arena_Wall{}".format(k), "World/Ruins", (x, y, gz(x, y) + 2.0), (1.2, 10.8, 6.0), yaw=ang,
              mat="MI_DarkStone", tags=("ArenaWall", "Wall"))
    for i, ang in enumerate((40.0, 160.0, 280.0)):
        x = hx + 14 * math.cos(math.radians(ang))
        y = hy + 14 * math.sin(math.radians(ang))
        shape("Arena_Pillar{}".format(i), "World/Ruins", (x, y, gz(x, y) + 3.0), (2.2, 2.2, 6.0), mat="MI_Stone",
              mesh="Cylinder", tags=("ArenaWall", "Wall"))
    gx = hx + 30 * math.cos(math.radians(150))
    gy = hy + 30 * math.sin(math.radians(150))
    spot("Spot_ArenaGate", gx, gy, yaw=150, folder="Spots/Ruins")
    spot("Spot_ArenaCenter", hx, hy, yaw=150, folder="Spots/Ruins")
    for i, ang in enumerate((100.0, 200.0)):
        spot("Spot_ArenaSummon_{}".format(i + 1), hx + 22 * math.cos(math.radians(ang)),
             hy + 22 * math.sin(math.radians(ang)), folder="Spots/Ruins")
    for i, (x, y) in enumerate(((330, -300), (282, -352), (318, -348), (272, -312))):
        shape("Ruins_Rubble{}".format(i), "World/Ruins", (x, y, gz(x, y) + 0.4), (2.5, 1.6, 1.0), yaw=i * 40,
              mat="MI_Stone")
    print("ruins ok")


# hiding bushes (BP_HideBush): at the camp entrance, one just inside the camp beside a patrol route, and beside
# the forest road where patrol A walks; (x, y, yaw) in metres
COVER_BUSHES = [(229, 68, 10), (226, 92, 70), (238, 105, 140), (243, 64, 35), (124, -254, 0), (171, -257, 55),
                (140, -236, 120)]


def step_cover():
    clear("World/Cover")
    cls = bp_class("BP_HideBush")
    for i, (x, y, yaw) in enumerate(COVER_BUSHES):
        actor(cls, "HideBush_{}".format(i + 1), "World/Cover", (x, y, gz(x, y) - 0.1), yaw=yaw)
    print("cover bushes:", len(COVER_BUSHES))


STEPS = {"env": step_env, "roads": step_roads, "river": step_river, "village": step_village, "farm": step_farm,
         "camp": step_camp, "forest": step_forest, "ruins": step_ruins, "cover": step_cover}


def main():
    for s in (globals().get("HM_STEPS") or []):
        STEPS[s]()
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()


main()
