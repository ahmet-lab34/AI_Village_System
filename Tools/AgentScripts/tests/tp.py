"""PIE teleport probe: puts the player at a named place, looking at what to film or screenshot.
Commands: list | village | shop | farm | bridge | wall | road | camp | gate
Rook follows by himself: more than 40 m away and not seen, he teleports to a hidden spot near you."""
import sys  # noqa: E402
# The agent's MCP runner defines HM_STEPS; the editor's "py <file> <args>" command passes sys.argv instead.
HM_STEPS = globals().get("HM_STEPS") or sys.argv[1:]

import math
import unreal

# place: (where, note). where = (x m, y m, look-at x m, look-at y m) with X = east, Y = south as in ai_design.md §1,
# or the label of a target point / None for the PlayerStart (stand there, face its direction).
PLACES = {
    "village": (None, "the start in the village"),
    "shop": ("Spot_Shop_Customer", "in front of Mira's stall: press E (open 08:00-20:00)"),
    "farm": ((-14.0, 226.0, 2.0, 256.0), "the fields: the farmers work here 06-12 and 14-19"),
    "bridge": ((-120.0, -50.0, -120.0, -110.0), "the only river crossing"),
    "wall": ((72.0, -248.0, 48.6, -259.5), "the Old Wall: road patrol B walks along it and takes the drop (Nav Link)"),
    "road": ((72.0, -248.0, 150.0, -246.0), "the forest road: road patrol A walks east of here"),
    "camp": ((205.0, 70.0, 262.0, 80.0), "the bandit camp, just outside the bandits' 15 m sight range"),
    "gate": ((262.0, -297.0, 300.0, -320.0), "outside the arena gate: walk in to wake The Warden"),
}


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def ground_z(w, x, y, ignore):
    hit = unreal.SystemLibrary.line_trace_single(
        w, unreal.Vector(x, y, 20000.0), unreal.Vector(x, y, -5000.0), unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
        False, ignore, unreal.DrawDebugTrace.NONE, True)
    if hit is None:
        return None
    t = hit.to_tuple()
    return t[4].z if t[0] else None  # (blocking_hit, ..., location, ...)


def target(w, label):
    for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.TargetPoint):
        if a.get_actor_label() == label:
            return a
    return None


def go(w, pc, p, name):
    where, note = PLACES[name]
    if where is None or isinstance(where, str):
        a = (unreal.GameplayStatics.get_all_actors_of_class(w, unreal.PlayerStart) or [None])[0] if where is None \
            else target(w, where)
        if a is None:
            print("tp %s: actor %s not found" % (name, where or "PlayerStart"))
            return
        loc = a.get_actor_location() + unreal.Vector(0.0, 0.0, 10.0)
        yaw = a.get_actor_rotation().yaw
    else:
        x, y, lx, ly = (v * 100.0 for v in where)
        z = ground_z(w, x, y, [p])
        if z is None:
            print("tp %s: no ground under (%.0f, %.0f) m" % (name, x / 100.0, y / 100.0))
            return
        loc = unreal.Vector(x, y, z + 100.0)
        yaw = math.degrees(math.atan2(ly - y, lx - x))
    p.set_actor_location(loc, False, True)
    pc.set_control_rotation(unreal.Rotator(roll=0.0, pitch=-8.0, yaw=yaw))
    l = p.get_actor_location()
    print("tp %-8s player at (%.0f, %.0f, %.1f) m, yaw %.0f: %s" % (name, l.x / 100.0, l.y / 100.0, l.z / 100.0, yaw, note))


def main():
    steps = list(HM_STEPS) or ["list"]  # noqa: F821
    if steps == ["list"]:
        for k, (_, note) in PLACES.items():
            print("  %-8s %s" % (k, note))
        return
    w = world()
    if not w:
        print("no PIE world: press Play first")
        return
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    p = pc.get_controlled_pawn()
    for s in steps:
        if s in PLACES:
            go(w, pc, p, s)
        elif s == "list":
            print(", ".join(PLACES))
        else:
            print("unknown place '%s'; places: %s" % (s, ", ".join(PLACES)))


main()
