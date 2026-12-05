"""PIE Warden probe. Commands:
info | tpa <dist m> <angle deg> | tpw <dist m> (player that far in front of the Warden) | heal | hurt <dmg> |
dodge <m> (player sideways from the charge line) | kill_player | shop | bandits |
dil <f> (global time dilation, for screenshots of short telegraphs) | proj | rookhit <dmg> (damage from Rook)"""
import sys  # noqa: E402
# The agent's MCP runner defines HM_STEPS; the editor's "py <file> <args>" command passes sys.argv instead.
HM_STEPS = globals().get("HM_STEPS") or sys.argv[1:]

import math
import unreal

ACTS = ("Approach", "Slam", "Charge", "Throw", "Summon", "Guard", "PhaseShift")


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def all_of(w, path):
    return list(unreal.GameplayStatics.get_all_actors_of_class(w, unreal.load_class(None, path)))


def fmt(v):
    return "(%d,%d,%d)" % (v.x, v.y, v.z)


def g(o, n):
    try:
        return o.get_editor_property(n)
    except Exception as e:  # noqa
        return "?" + str(e)[:30]


def tagtxt(t):
    s = t.export_text() if hasattr(t, "export_text") else str(t)
    return s.replace('(TagName="', "").replace('")', "")


def info(w, p, wd, ar):
    if wd is None:
        print("no Warden")
        return
    c = wd.get_controller()
    st = "-"
    if c:
        bc = c.get_component_by_class(unreal.StateTreeAIComponent)
        st = str(bc.get_state_tree_run_status()).split(".")[-1] if bc else "no comp"
    act = g(wd, "Act")
    d = (wd.get_actor_location() - p.get_actor_location()).length() / 100.0
    print("ACT=%s STEP=%s busy=%s awake=%s hp=%.0f/%.0f ph=%s tag=%s stun=%s rage=%s shift=%s | DistM=%.1f S=%.0f C=%.0f T=%.0f U=%.0f | spd=%d d=%.1fm st=%s" % (
        ACTS[act] if 0 <= act < len(ACTS) else act, g(wd, "ActStep"), g(wd, "bBusy"), g(wd, "bAwake"), g(wd, "HP"), g(wd, "MaxHP"),
        g(wd, "Phase"), tagtxt(g(wd, "AIStateTag")), g(wd, "bStunned"), g(wd, "bEnraged"), g(wd, "bPhaseShift"), g(wd, "DistM"),
        g(wd, "SlamReady"), g(wd, "ChargeReady"), g(wd, "ThrowReady"), g(wd, "SummonReady"),
        wd.get_velocity().length(), d, st))
    gate = ar.get_editor_property("Gate") if ar else None
    print("     arena fight=%s done=%s gate_vis=%s gate_col=%s | player hp=%.0f gold=%s at %s | warden at %s | summoned=%d" % (
        g(ar, "bFightOn"), g(ar, "bDone"), gate.is_visible() if gate else "?",
        gate.get_collision_profile_name() if gate else "?", g(p, "HP"), g(p, "Gold"), fmt(p.get_actor_location()),
        fmt(wd.get_actor_location()), len(g(wd, "Summoned"))))


def main():
    w = world()
    if not w:
        print("no PIE world")
        return
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    p = pc.get_controlled_pawn()
    wds = all_of(w, "/Game/Hollowmere/Characters/BP_Warden.BP_Warden_C")
    wd = wds[0] if wds else None
    ars = all_of(w, "/Game/Hollowmere/World/BP_BossArena.BP_BossArena_C")
    ar = ars[0] if ars else None
    center = ar.get_editor_property("Center") if ar else unreal.Vector(30000, -32000, 1590)
    steps = list(HM_STEPS)  # noqa: F821
    i = 0
    while i < len(steps):
        s = steps[i]
        if s == "info":
            info(w, p, wd, ar)
        elif s == "tpa":  # player at <dist m> / <angle deg> from the arena centre, facing the centre
            dist, ang = float(steps[i + 1]), float(steps[i + 2]); i += 2
            a = math.radians(ang)
            loc = unreal.Vector(center.x + math.cos(a) * dist * 100.0, center.y + math.sin(a) * dist * 100.0, center.z + 20.0)
            p.set_actor_location(loc, False, True)
            pc.set_control_rotation(unreal.Rotator(roll=0.0, pitch=-10.0, yaw=ang + 180.0))
            print("player at", fmt(p.get_actor_location()), "dist from centre %.1f m" % ((p.get_actor_location() - center).length() / 100.0))
        elif s == "tpw":  # player <dist m> in front of the Warden
            dist = float(steps[i + 1]); i += 1
            f = wd.get_actor_forward_vector()
            loc = wd.get_actor_location() + f * (dist * 100.0)
            p.set_actor_location(unreal.Vector(loc.x, loc.y, center.z + 20.0), False, True)
            yaw = math.degrees(math.atan2(-f.y, -f.x))
            pc.set_control_rotation(unreal.Rotator(roll=0.0, pitch=-10.0, yaw=yaw))
            print("player %.1f m in front of the Warden at" % dist, fmt(p.get_actor_location()))
        elif s == "dodge":  # sideways from the locked charge direction
            dist = float(steps[i + 1]); i += 1
            cd = wd.get_editor_property("ChargeDir")
            side = unreal.Vector(-cd.y, cd.x, 0.0)
            loc = p.get_actor_location() + side * (dist * 100.0)
            p.set_actor_location(unreal.Vector(loc.x, loc.y, center.z + 20.0), False, True)
            print("player dodged to", fmt(p.get_actor_location()))
        elif s == "dil":  # global time dilation (screenshots of short telegraphs)
            f = float(steps[i + 1]); i += 1
            unreal.GameplayStatics.set_global_time_dilation(w, f)
            print("time dilation", f)
        elif s == "proj":
            pj = all_of(w, "/Game/Hollowmere/Core/BP_Projectile.BP_Projectile_C")
            print("projectiles:", len(pj), [(fmt(x.get_actor_location()), g(x, "Kind"), g(x, "Team"), int(x.get_velocity().length())) for x in pj][:4])
        elif s == "heal":
            p.call_method("HealBy", (1000.0,))
            print("player hp", g(p, "HP"))
        elif s == "hurt":
            dmg = float(steps[i + 1]); i += 1
            before = g(wd, "HP")
            wd.call_method("HandleDamage", (dmg, p))
            print("warden hurt %.0f: hp %.0f -> %.0f" % (dmg, before, g(wd, "HP")))
        elif s == "rookhit":  # damage from Rook (must never kill the Warden)
            dmg = float(steps[i + 1]); i += 1
            rk = all_of(w, "/Game/Hollowmere/Characters/BP_Rook.BP_Rook_C")
            before = g(wd, "HP")
            wd.call_method("HandleDamage", (dmg, rk[0]))
            print("rook hit %.0f: hp %.0f -> %.0f dead=%s" % (dmg, before, g(wd, "HP"), g(wd, "bDead")))
        elif s == "kill_player":
            p.call_method("HandleDamage", (5000.0, wd))
            print("player hp", g(p, "HP"), "dead", g(p, "bDead"))
        elif s == "shop":
            sh = all_of(w, "/Game/Hollowmere/Core/BP_Shop.BP_Shop_C")
            print("shop ember unlocked:", g(sh[0], "bEmberUnlocked") if sh else "no shop", "| player gold", g(p, "Gold"))
        elif s == "bandits":
            for b in g(wd, "Summoned"):
                if b:
                    c = b.get_controller()
                    bb = c.get_editor_property("BBC") if c else None
                    t = bb.get_value_as_object("TargetActor") if bb else None
                    print("  summoned", b.get_name(), "hp", g(b, "HP"), "at", fmt(b.get_actor_location()),
                          "alert", bb.get_value_as_enum("AlertState") if bb else "-", "target", t.get_name() if t else None)
                else:
                    print("  summoned: None")
        i += 1


main()
