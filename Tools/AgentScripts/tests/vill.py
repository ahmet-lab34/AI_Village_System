"""PIE villager probe. args: info | hour <h> | tpv <name> <cm> | noise ... (see main)"""
import sys  # noqa: E402
# The agent's MCP runner defines HM_STEPS; the editor's "py <file> <args>" command passes sys.argv instead.
HM_STEPS = globals().get("HM_STEPS") or sys.argv[1:]
import unreal

ACTS = ["Work", "Market", "Inn", "Home", "Flee"]


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def villagers(w):
    cls = unreal.load_class(None, "/Game/Hollowmere/Characters/BP_Villager.BP_Villager_C")
    return list(unreal.GameplayStatics.get_all_actors_of_class(w, cls))


def tod(w):
    cls = unreal.load_class(None, "/Game/Hollowmere/Core/BP_TimeOfDay.BP_TimeOfDay_C")
    a = unreal.GameplayStatics.get_all_actors_of_class(w, cls)
    return a[0] if a else None


def fmt(v):
    return "(%d,%d,%d)" % (v.x, v.y, v.z)


def info(w, p):
    t = tod(w)
    print("hour %.2f day %s" % (t.get_editor_property("Hours"), t.get_editor_property("Day")) if t else "no TOD")
    for v in villagers(w):
        c = v.get_controller()
        bb = c.get_editor_property("BBC") if c else None
        act = dest = "?"
        d = -1
        if bb:
            a = bb.get_value_as_enum("Activity")
            act = ACTS[a] if a < 5 else a
            dv = bb.get_value_as_vector("Destination")
            dest = fmt(dv)
            d = (v.get_actor_location() - dv).length()
        m = v.get_current_montage()
        dp = (v.get_actor_location() - p.get_actor_location()).length() if p else -1
        print("%-16s %-7s dDest=%-6d spd=%-4d montage=%-14s dPlayer=%-6d at %s cur=%s tag=%s" % (
            v.get_actor_label()[:16] if hasattr(v, "get_actor_label") else v.get_name()[:16], act, d,
            v.get_velocity().length(), m.get_name() if m else "-", dp, fmt(v.get_actor_location()),
            c.get_editor_property("CurActivity") if c else None,
            v.get_editor_property("AIStateTag").export_text() if hasattr(v.get_editor_property("AIStateTag"), "export_text") else ""))


def main():
    w = world()
    if not w:
        print("no PIE world")
        return
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    p = pc.get_controlled_pawn() if pc else None
    steps = list(HM_STEPS)
    i = 0
    while i < len(steps):
        s = steps[i]
        if s == "info":
            info(w, p)
        elif s == "hour":  # hour H
            h = float(steps[i + 1])
            i += 1
            t = tod(w)
            cur = t.get_editor_property("Hours")
            t.call_method("SkipHours", ((h - cur) % 24.0,))
            print("hour", round(cur, 2), "->", round(t.get_editor_property("Hours"), 2))
        elif s == "tp":  # tp x y z (cm)
            x, y, z = float(steps[i + 1]), float(steps[i + 2]), float(steps[i + 3])
            i += 3
            p.set_actor_location(unreal.Vector(x, y, z), False, True)
            print("player at", fmt(p.get_actor_location()))
        elif s == "tpv":  # tpv <name part> <dist cm>
            key, dd = steps[i + 1], float(steps[i + 2])
            i += 2
            v = [x for x in villagers(w) if key in x.get_name() or key in str(x.get_editor_property("DisplayName"))][0]
            p.set_actor_location(v.get_actor_location() + v.get_actor_forward_vector() * dd + unreal.Vector(0, 0, 30), False, True)
            print("player near", v.get_name())
        elif s == "noise":
            p.call_method("EmitNoise", ("Combat", 2500.0))
            print("combat noise at", fmt(p.get_actor_location()))
        elif s == "player":
            print("player", fmt(p.get_actor_location()), "prompt:", p.get_editor_property("PromptMsg"))
        elif s == "names":
            for v in villagers(w):
                print(v.get_name(), str(v.get_editor_property("DisplayName")), v.get_editor_property("Job"))
        i += 1


main()
