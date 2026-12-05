"""sync_tuning.py - copy the AI numbers that Blueprints cannot change at runtime from DA_AITuning into the
assets that hold them, and report every mismatch.

Why it exists: in UE 5.8 the sense settings of an AIPerceptionComponent (sight radius, lose-sight radius,
vision angle, hearing range, max age) and the distances inside EQS generators and tests are asset data. No
Blueprint node changes them while the game runs. Every other AI number is read from DA_AITuning at runtime
(Blueprints read Tuning.*, Behavior Tree waits and radii come from blackboard keys the controllers fill from
DA_AITuning on possess). So after changing one of the fields listed in PERCEPTION or EQS_SPEC below in
DA_AITuning, run this script with PIE stopped:

    check  (default)  print every asset value next to its DA_AITuning value; change nothing
    apply             write the DA_AITuning values into the AIControllers and EQS queries, compile and save them

How to run it in the editor (Output Log, Python console, or Tools > Execute Python Script for "check"):
    py "<project>/Tools/AgentScripts/sync_tuning.py" check
    py "<project>/Tools/AgentScripts/sync_tuning.py" apply
The agent runs it through MCP, which sets HM_STEPS = ["check"] or ["apply"] first.
"""
import json
import re
import sys

import unreal

DA = "/Game/Hollowmere/Data/DA_AITuning.DA_AITuning"
AI = "/Game/Hollowmere/AI"

# (AIController Blueprint, sense config class, {config property: DA_AITuning field})
PERCEPTION = [
    (AI + "/Bandit/AIC_Bandit", unreal.AISenseConfig_Sight,
     {"sight_radius": "BanditSightRadius", "lose_sight_radius": "BanditLoseSightRadius",
      "peripheral_vision_angle_degrees": "BanditHalfAngle", "max_age": "BanditMaxAge",
      "auto_success_range_from_last_seen_location": "BanditAutoSeeRange",
      "point_of_view_backward_offset": "BanditSightBackOffset", "near_clipping_radius": "BanditSightNearClip"}),
    (AI + "/Bandit/AIC_Bandit", unreal.AISenseConfig_Hearing, {"hearing_range": "BanditHearingRange"}),
    (AI + "/Villager/AIC_Villager", unreal.AISenseConfig_Hearing, {"hearing_range": "CombatHearingRange"}),
    (AI + "/Rook/AIC_Rook", unreal.AISenseConfig_Sight,
     {"sight_radius": "RookSightRadius", "lose_sight_radius": "RookLoseSightRadius",
      "peripheral_vision_angle_degrees": "RookHalfAngle"}),
    (AI + "/Warden/AIC_Warden", unreal.AISenseConfig_Sight,
     {"sight_radius": "BossSightRadius", "lose_sight_radius": "BossLoseSightRadius",
      "peripheral_vision_angle_degrees": "BossHalfAngle"}),
]

# (EQS query, [(node, property, DA_AITuning field)]); node "gen" = the donut generator of the first option,
# "test:<class>" = the first test of that class that has the property
EQS_SPEC = [
    (AI + "/Bandit/EQS_Cover", [("gen", "OuterRadius", "BanditCoverRadius")]),
    (AI + "/Bandit/EQS_ArcherSpot", [("gen", "InnerRadius", "ArcherMin"), ("gen", "OuterRadius", "ArcherMax")]),
    (AI + "/Bandit/EQS_Circle", [("gen", "InnerRadius", "BanditCircleMin"), ("gen", "OuterRadius", "BanditCircleMax")]),
    (AI + "/Bandit/EQS_SearchPoint", [("gen", "OuterRadius", "BanditSearchRadius")]),
    (AI + "/Bandit/EQS_Flee", [("gen", "InnerRadius", "BanditFleeMin"), ("gen", "OuterRadius", "BanditFleeMax"),
                               ("test:EnvQueryTest_Distance", "FloatValueMin", "BanditFleeMin")]),
    (AI + "/Rook/EQS_FollowSpot", [("gen", "InnerRadius", "RookFollowMin"), ("gen", "OuterRadius", "RookFollowMax")]),
    (AI + "/Rook/EQS_RookCombatSpot", [("gen", "InnerRadius", "RookAssistMin"), ("gen", "OuterRadius", "RookAssistMax")]),
]

EPS = 0.01


def mode():
    steps = globals().get("HM_STEPS")
    if steps:
        return steps[0]
    return sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ("check", "apply") else "check"


def perception_template(bp_path):
    bp = unreal.load_asset(bp_path)
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    for h in sds.k2_gather_subobject_data_for_blueprint(bp):
        o = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h))
        if isinstance(o, unreal.AIPerceptionComponent):
            return bp, o
    return bp, None


def sync_perception(da, apply, rows):
    touched = {}
    for bp_path, cfg_cls, fields in PERCEPTION:
        name = bp_path.rsplit("/", 1)[-1]
        bp, comp = perception_template(bp_path)
        if comp is None:
            rows.append((name, cfg_cls.__name__, "-", "-", "NO PERCEPTION COMPONENT"))
            continue
        cfg = next((c for c in comp.get_editor_property("senses_config") if isinstance(c, cfg_cls)), None)
        if cfg is None:
            rows.append((name, cfg_cls.__name__, "-", "-", "SENSE MISSING"))
            continue
        for prop, field in fields.items():
            want = float(da.get_editor_property(field))
            have = float(cfg.get_editor_property(prop))
            if abs(want - have) <= EPS:
                rows.append((name, prop, have, want, "ok"))
                continue
            if apply:
                comp.modify()
                cfg.modify()
                cfg.set_editor_property(prop, want)
                touched[bp_path] = bp
                rows.append((name, prop, have, want, "FIXED"))
            else:
                rows.append((name, prop, have, want, "MISMATCH (%s)" % field))
    for bp_path, bp in touched.items():
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        unreal.EditorAssetLibrary.save_asset(bp_path, only_if_is_dirty=False)
    return len(touched)


def provider_value(text):
    m = re.search(r"DefaultValue=(-?[0-9.]+)", text or "")
    return float(m.group(1)) if m else None


def sync_eqs(da, apply, rows):
    eqs = unreal.EnvQueryService
    touched = 0
    for path, specs in EQS_SPEC:
        name = path.rsplit("/", 1)[-1]
        q = json.loads(eqs.get_query(path))
        opts = q.get("options", [])
        if not opts:
            rows.append((name, "-", "-", "-", "NO OPTION"))
            continue
        opt = opts[0]
        changed = False
        for node, prop, field in specs:
            if node == "gen":
                node_path, props = opt["path"], opt.get("properties", {})
            else:
                cls = node.split(":", 1)[1]
                test = next((t for t in opt.get("tests", []) if t.get("class") == cls and prop in t.get("properties", {})), None)
                if test is None:
                    rows.append((name, prop, "-", "-", "TEST MISSING (%s)" % cls))
                    continue
                node_path, props = test["path"], test["properties"]
            # get_query leaves out properties that still have the class default (donut inner 300, outer 1000),
            # so read those one by one
            have = provider_value(props.get(prop) or eqs.get_property_value(path, node_path, prop))
            want = float(da.get_editor_property(field))
            if have is not None and abs(want - have) <= EPS:
                rows.append((name, prop, have, want, "ok"))
                continue
            if apply:
                r = eqs.set_data_provider_value(path, node_path, prop, str(want))
                ok = getattr(r, "success", True)
                rows.append((name, prop, have, want, "FIXED" if ok else "WRITE FAILED"))
                changed = changed or ok
            else:
                rows.append((name, prop, have, want, "MISMATCH (%s)" % field))
        if changed:
            eqs.compile_and_save(path)
            touched += 1
    return touched


def main():
    m = mode()
    apply = m == "apply"
    da = unreal.load_asset(DA)
    if da is None:
        print("DA_AITuning not found at", DA)
        return
    rows = []
    n_bp = sync_perception(da, apply, rows)
    n_eqs = sync_eqs(da, apply, rows)
    print("sync_tuning %s: %d values checked" % (m, len(rows)))
    for asset, prop, have, want, status in rows:
        if status != "ok" or m == "check":
            print("  %-20s %-32s asset=%-8s DA=%-8s %s" % (asset, prop, have, want, status))
    bad = [r for r in rows if r[4] not in ("ok", "FIXED")]
    print("mismatches left: %d | controllers saved: %d | queries saved: %d" % (len(bad), n_bp, n_eqs))


main()
