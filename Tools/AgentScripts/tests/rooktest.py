"""PIE Rook probe. Commands: info | fwd <cm> | side <cm> | cmd <n> | target <bandit index> | hurt <dmg> |
bump | look | banditinfo"""
import sys  # noqa: E402
# The agent's MCP runner defines HM_STEPS; the editor's "py <file> <args>" command passes sys.argv instead.
HM_STEPS = globals().get("HM_STEPS") or sys.argv[1:]

import math
import unreal


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def all_of(w, path):
    return list(unreal.GameplayStatics.get_all_actors_of_class(w, unreal.load_class(None, path)))


def fmt(v):
    return "(%d,%d,%d)" % (v.x, v.y, v.z)


def info(w, p, rook):
    c = rook.get_controller()
    bb = c.get_editor_property("BBC")
    d = (rook.get_actor_location() - p.get_actor_location()).length()
    tgt = bb.get_value_as_object("TargetActor")
    fl = bb.get_value_as_vector("FollowLocation")
    print("rook d=%-5d spd=%-4d hp=%-5.0f tag=%s cmd=%s cur=%s | follow %s (%.0f from player) cand set=%s | target=%s vis=%s | step=%s | playerCmd=%s link=%s" % (
        d, rook.get_velocity().length(), rook.get_editor_property("HP"),
        rook.get_editor_property("AIStateTag").export_text() if hasattr(rook.get_editor_property("AIStateTag"), "export_text") else "",
        bb.get_value_as_enum("Command"), c.get_editor_property("CurCmd"), fmt(fl),
        (fl - p.get_actor_location()).length(), bb.is_vector_value_set("FollowCandidate"),
        tgt.get_name() if tgt else None, bb.get_value_as_bool("TargetVisible"), bb.get_value_as_bool("WantsStepAside"),
        p.get_editor_property("RookCmd"), p.get_editor_property("Rook").get_name() if p.get_editor_property("Rook") else None))
    print("     player hp=%.0f at %s  rook at %s" % (p.get_editor_property("HP"), fmt(p.get_actor_location()), fmt(rook.get_actor_location())))


def main():
    w = world()
    if not w:
        print("no PIE world")
        return
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    p = pc.get_controlled_pawn()
    rooks = all_of(w, "/Game/Hollowmere/Characters/BP_Rook.BP_Rook_C")
    rook = rooks[0] if rooks else None
    steps = list(HM_STEPS)  # noqa: F821
    i = 0
    while i < len(steps):
        s = steps[i]
        if s == "info":
            info(w, p, rook)
        elif s in ("fwd", "side"):
            dist = float(steps[i + 1]); i += 1
            yaw = pc.get_control_rotation().yaw
            a = math.radians(yaw + (90.0 if s == "side" else 0.0))
            loc = p.get_actor_location() + unreal.Vector(math.cos(a) * dist, math.sin(a) * dist, 30.0)
            p.set_actor_location(loc, False, True)
            print("player moved", s, dist, "->", fmt(p.get_actor_location()))
        elif s == "tp":  # tp x y (cm): player to an absolute spot
            x, y = float(steps[i + 1]), float(steps[i + 2]); i += 2
            p.set_actor_location(unreal.Vector(x, y, p.get_actor_location().z + 30.0), False, True)
            print("player at", fmt(p.get_actor_location()))
        elif s == "cmd":
            n = int(steps[i + 1]); i += 1
            p.call_method("InCmd", (n,))
            print("InCmd", n)
        elif s == "target":
            k = int(steps[i + 1]); i += 1
            bandits = all_of(w, "/Game/Hollowmere/Characters/BP_Bandit.BP_Bandit_C")
            b = sorted(bandits, key=lambda x: (x.get_actor_location() - p.get_actor_location()).length())[k]
            p.call_method("OnDealtDamage", (b,))
            print("player target ->", b.get_name(), "hp", b.get_editor_property("HP"), "d=%.0f" % (b.get_actor_location() - p.get_actor_location()).length())
        elif s == "near":  # near <bandit index> <cm>: put the player cm away from the nearest-k bandit, facing it
            k, dist = int(steps[i + 1]), float(steps[i + 2]); i += 2
            bandits = all_of(w, "/Game/Hollowmere/Characters/BP_Bandit.BP_Bandit_C")
            b = sorted(bandits, key=lambda x: (x.get_actor_location() - p.get_actor_location()).length())[k]
            bl = b.get_actor_location()
            dirv = p.get_actor_location() - bl
            dirv.z = 0.0
            dirv = dirv.normal()
            p.set_actor_location(bl + dirv * dist + unreal.Vector(0, 0, 40), False, True)
            yaw = math.degrees(math.atan2(-dirv.y, -dirv.x))
            pc.set_control_rotation(unreal.Rotator(roll=0.0, pitch=-10.0, yaw=yaw))
            print("player %.0f cm from %s" % (dist, b.get_name()))
        elif s == "hurt":
            dmg = float(steps[i + 1]); i += 1
            p.call_method("HandleDamage", (dmg, None))
            print("player hurt", dmg, "->", p.get_editor_property("HP"))
        elif s == "bump":
            rl = rook.get_actor_location()
            dirv = rl - p.get_actor_location()
            dirv.z = 0.0
            dirv = dirv.normal()
            p.set_actor_location(rl - dirv * 120.0 + unreal.Vector(0, 0, 20), False, True)
            p.launch_character(dirv * 400.0, True, False)
            print("player launched into Rook")
        elif s == "banditinfo":
            for b in all_of(w, "/Game/Hollowmere/Characters/BP_Bandit.BP_Bandit_C"):
                print("  ", b.get_name(), "hp %.0f" % b.get_editor_property("HP"), "dRook %.0f" % (b.get_actor_location() - rook.get_actor_location()).length())
        i += 1


main()


def _tp_abs():
    pass
