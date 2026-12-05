"""Layer 3a - Enhanced Input assets and the shared character AnimBP. Steps: input abp wire montages throw upper."""
import importlib
import json
import sys

AGENT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)
import unreal  # noqa: E402
import hmlib  # noqa: E402
import dsl  # noqa: E402
importlib.reload(hmlib)
importlib.reload(dsl)

INPUT = "/Game/Hollowmere/Input"
ANIM = "/Game/Hollowmere/Anim"
MANNY = "/MoverExamples/Characters/Mannequins"
SEQ = MANNY + "/Animations/Manny/"

# action name -> (value type, [(key, [modifiers])])
ACTIONS = {
    "IA_Move": ("Axis2D", [("W", ["SwizzleAxis"]), ("S", ["SwizzleAxis", "Negate"]), ("A", ["Negate"]), ("D", [])]),
    "IA_Look": ("Axis2D", [("Mouse2D", [])]),
    "IA_Jump": ("Boolean", [("SpaceBar", [])]),
    "IA_Sprint": ("Boolean", [("LeftShift", [])]),
    "IA_Attack": ("Boolean", [("LeftMouseButton", [])]),
    "IA_Bolt": ("Boolean", [("RightMouseButton", [])]),
    "IA_Interact": ("Boolean", [("E", [])]),
    "IA_CmdFollow": ("Boolean", [("One", [])]),
    "IA_CmdStay": ("Boolean", [("Two", [])]),
    "IA_CmdAttack": ("Boolean", [("Three", [])]),
    "IA_UIUp": ("Boolean", [("Up", [])]),
    "IA_UIDown": ("Boolean", [("Down", [])]),
    "IA_UIBuy": ("Boolean", [("Enter", [])]),
    "IA_UISell": ("Boolean", [("BackSpace", [])]),
    "IA_UIClose": ("Boolean", [("Escape", [])]),
    "IA_TimeSkip": ("Boolean", [("T", [])]),
}


def step_input():
    IS = unreal.InputService
    hmlib.ensure_dirs(INPUT)
    for name, (vtype, _keys) in ACTIONS.items():
        path = "{}/{}".format(INPUT, name)
        if not IS.input_action_exists(path):
            r = IS.create_action(name, INPUT, vtype)
            print("action", name, r.success if hasattr(r, "success") else r)
    imc = INPUT + "/IMC_Hollow"
    if not IS.mapping_context_exists(imc):
        print("imc", IS.create_mapping_context("IMC_Hollow", INPUT, 0))
    # rebuild all mappings so the script stays idempotent
    while len(IS.get_mappings(imc)) > 0:
        IS.remove_mapping(imc, 0)
    for name, (_vtype, keys) in ACTIONS.items():
        for key, mods in keys:
            IS.add_key_mapping(imc, "{}/{}".format(INPUT, name), key)
            idx = len(IS.get_mappings(imc)) - 1
            for m in mods:
                IS.add_modifier(imc, idx, m)
    print("mappings:", len(IS.get_mappings(imc)))


def step_abp():
    """ABP_Hollow: Locomotion state machine (Idle/Walk/Run by Speed) -> DefaultSlot -> Output Pose."""
    AG = unreal.AnimGraphService
    path = ANIM + "/ABP_Hollow"
    hmlib.ensure_dirs(ANIM)
    if not hmlib.exists(path):
        f = unreal.AnimBlueprintFactory()
        f.set_editor_property("target_skeleton", hmlib.load(MANNY + "/Meshes/SK_Mannequin"))
        f.set_editor_property("parent_class", unreal.AnimInstance)
        unreal.AssetToolsHelpers.get_asset_tools().create_asset("ABP_Hollow", ANIM, unreal.AnimBlueprint, f)
    hmlib.var(path, "Speed", "float", "0.0")
    hmlib.var(path, "InAir", "bool", "false")
    hmlib.compile_bp(path, quiet=True)
    spec = {
        "states": [
            {"name": "Idle", "animation": SEQ + "MM_Idle", "loop": True, "pos": [0, 0]},
            {"name": "Walk", "animation": SEQ + "MM_Walk_Fwd", "loop": True, "pos": [350, -150]},
            {"name": "Run", "animation": SEQ + "MM_Run_Fwd", "loop": True, "pos": [700, 0]},
            {"name": "Fall", "animation": SEQ + "MM_Fall_Loop", "loop": True, "pos": [350, 250]},
        ],
        "transitions": [
            {"from": "Idle", "to": "Walk", "rule": {"type": "comparison", "variable": "Speed", "op": "greater", "value": 20}, "blend": 0.2},
            {"from": "Walk", "to": "Idle", "rule": {"type": "comparison", "variable": "Speed", "op": "less_equal", "value": 20}, "blend": 0.25},
            {"from": "Walk", "to": "Run", "rule": {"type": "comparison", "variable": "Speed", "op": "greater", "value": 330}, "blend": 0.25},
            {"from": "Run", "to": "Walk", "rule": {"type": "comparison", "variable": "Speed", "op": "less_equal", "value": 330}, "blend": 0.25},
            {"from": "Run", "to": "Idle", "rule": {"type": "comparison", "variable": "Speed", "op": "less_equal", "value": 20}, "blend": 0.3},
            {"from": "Idle", "to": "Fall", "rule": {"type": "bool", "variable": "InAir"}, "blend": 0.2},
            {"from": "Walk", "to": "Fall", "rule": {"type": "bool", "variable": "InAir"}, "blend": 0.2},
            {"from": "Run", "to": "Fall", "rule": {"type": "bool", "variable": "InAir"}, "blend": 0.2},
            {"from": "Fall", "to": "Idle", "rule": {"type": "bool", "variable": "InAir", "invert": True}, "blend": 0.15},
        ],
        "entry": "Idle",
    }
    if not [m for m in AG.list_state_machines(path) if m.machine_name.startswith("Locomotion")]:
        sm = AG.add_state_machine(path, "Locomotion", -600.0, 0.0)
        print("state machine node:", sm)
    print("build:", AG.build_state_machine(path, "Locomotion", json.dumps(spec), -600.0, 0.0)[:600])
    print("graphs:", [(g.graph_name, getattr(g, "graph_type", "")) for g in AG.list_graphs(path)])
    print("machines:", [(m.machine_name, getattr(m, "node_id", "")) for m in AG.list_state_machines(path)])


def step_abp_wire():
    AG = unreal.AnimGraphService
    path = ANIM + "/ABP_Hollow"
    machines = AG.list_state_machines(path)
    sm_id = None
    for m in machines:
        if m.machine_name.startswith("Locomotion"):
            sm_id = getattr(m, "node_id", None) or getattr(m, "node_guid", None)
            print("machine fields:", m)
    # idempotent: drop any slot node from an earlier run, then add exactly one
    for n in hmlib.nodes_of(path, "AnimGraph"):
        if "Slot" in n.node_type:
            unreal.BlueprintService.delete_node(path, "AnimGraph", n.node_id)
    slot = AG.add_slot_node(path, "AnimGraph", "DefaultSlot", -250.0, 0.0)
    print("slot:", slot, "sm:", sm_id)
    print("sm->slot:", AG.connect_anim_nodes(path, "AnimGraph", sm_id, "Pose", slot, "Source"))
    print("slot->out:", AG.connect_to_output_pose(path, "AnimGraph", slot, "Pose"))
    hmlib.wipe(path, "EventGraph", keep=())
    err = dsl.write(path, "EventGraph", """(event EventBlueprintUpdateAnimation (DeltaTimeX)
  (bind pawn (Animation|TryGetPawnOwner))
  (bind ch (Utilities|Casting|CastToCharacter :Object pawn)
    (:then
      (set! Speed (Math|Vector|VectorLengthXY (Transformation|GetVelocity :self ch)))
      (set! InAir (Movement|IsFalling :self (Class|Character|GetCharacterMovement :self ch))))
    (:CastFailed)))""")
    print("eventgraph:", err)
    hmlib.compile_bp(path)


def step_montages():
    """Montages used by gameplay (attack lunge, work poses, death)."""
    hmlib.ensure_dirs(ANIM)
    AM = unreal.AnimMontageService
    for name, seq in (("AM_Lunge", "MM_Dash_Forward"), ("AM_WorkCrouch", "MM_Unarmed_Crouch_Idle"),
                      ("AM_Hammer", "MM_Unarmed_Crouch_Entry"), ("AM_Idle", "MM_Idle"), ("AM_Slam", "MM_Land"),
                      ("AM_Jump", "MM_Jump")):
        path = "{}/{}".format(ANIM, name)
        if hmlib.exists(path):
            continue
        r = AM.create_montage_from_animation(SEQ + seq, ANIM, name)
        print("montage", name, r)


# ----------------------------------------------------------------------------- throw (RMB)
# No throw clip ships with the project, so AS_Throw is authored here: a copy of MM_Idle whose spine and right
# arm are re-keyed. Each key pose gives the upper arm and forearm a target direction in component space
# (Manny faces +Y, his right side is -X, up is +Z) and the spine a twist (about Z) and lean (about X).
# Between key poses the directions are blended with smoothstep; the first and last pose are the idle itself.
THROW_KEYS = [  # (time s, spine twist deg, spine lean deg, upper-arm dir, forearm dir); None = as in idle
    (0.00, 0.0, 0.0, None, None),
    (0.22, 28.0, -6.0, (-0.60, -0.40, 0.55), (0.05, -0.35, 1.0)),    # wind-up: arm back, hand above the head
    (0.36, -22.0, 10.0, (-0.30, 0.80, 0.50), (-0.05, 1.0, 0.25)),    # release: arm whips forward, high
    (0.52, -30.0, 14.0, (-0.10, 0.80, -0.45), (0.10, 0.75, -0.65)),  # follow-through: forward and down
    (0.80, 0.0, 0.0, None, None),
]
THROW_LEN = 0.80


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def _qinv(q):
    return (-q[0], -q[1], -q[2], q[3])


def _qrot(q, v):
    p = _qmul(_qmul(q, (v[0], v[1], v[2], 0.0)), _qinv(q))
    return (p[0], p[1], p[2])


def _qaxis(axis, deg):
    import math
    s = math.sin(math.radians(deg) / 2.0)
    return (axis[0] * s, axis[1] * s, axis[2] * s, math.cos(math.radians(deg) / 2.0))


def _norm(v):
    import math
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


def _qbetween(a, b):
    import math
    a, b = _norm(a), _norm(b)
    d = sum(x * y for x, y in zip(a, b))
    if d > 0.99999:
        return (0.0, 0.0, 0.0, 1.0)
    c = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    if d < -0.99999:
        return (0.0, 0.0, 1.0, 0.0)
    q = (c[0], c[1], c[2], 1.0 + d)
    n = math.sqrt(sum(x * x for x in q))
    return tuple(x / n for x in q)


def _throw_pose(t):
    """Key-pose values at time t: (twist, lean, upper dir or None, fore dir or None, the two keys, alpha)."""
    for k0, k1 in zip(THROW_KEYS, THROW_KEYS[1:]):
        if k0[0] <= t <= k1[0]:
            a = (t - k0[0]) / (k1[0] - k0[0])
            return k0, k1, a * a * (3.0 - 2.0 * a)
    return THROW_KEYS[-1], THROW_KEYS[-1], 0.0


def step_throw():
    """AS_Throw (re-keyed copy of MM_Idle) + AM_Throw on the UpperBody slot, played to THROW_LEN."""
    # Updated in place on later runs: deleting AS_Throw / AM_Throw would leave BP_Player's PlayAnimMontage node
    # and the montage pointing at a dead asset (the throw then silently does not play).
    EAL = unreal.EditorAssetLibrary
    src, dst = SEQ + "MM_Idle", ANIM + "/AS_Throw"
    if not EAL.does_asset_exist(dst):
        EAL.duplicate_asset(src, dst)
    seq = hmlib.load(dst)
    idle = hmlib.load(src)       # source poses always come from MM_Idle, so re-running does not stack edits
    chain = ["root", "pelvis", "spine_01", "spine_02", "spine_03", "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r"]
    edit = ("spine_01", "spine_02", "spine_03", "upperarm_r", "lowerarm_r")
    frames = unreal.AnimSequenceService.get_animation_frame_count(dst)
    keys = {b: ([], [], []) for b in edit}
    for f in range(frames):
        t = f / 30.0
        loc = {}
        for b in chain:
            tr = unreal.AnimationLibrary.get_bone_pose_for_frame(idle, b, f, False)
            q = tr.rotation
            loc[b] = [(q.x, q.y, q.z, q.w), (tr.translation.x, tr.translation.y, tr.translation.z), tr.scale3d]
        k0, k1, a = _throw_pose(t) if t <= THROW_LEN else (THROW_KEYS[-1], THROW_KEYS[-1], 0.0)
        twist = k0[1] + (k1[1] - k0[1]) * a
        lean = k0[2] + (k1[2] - k0[2]) * a
        comp = {}
        parent = ((0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0))
        for b in chain:
            lr, lp, _s = loc[b]
            pr, pp = parent
            cr = _qmul(pr, lr)
            cp = tuple(x + y for x, y in zip(pp, _qrot(pr, lp)))
            if b in ("spine_01", "spine_02", "spine_03"):   # spread the twist and lean over three bones
                d = _qmul(_qaxis((0.0, 0.0, 1.0), twist / 3.0), _qaxis((1.0, 0.0, 0.0), -lean / 3.0))
                cr = _qmul(d, cr)
            elif b in ("upperarm_r", "lowerarm_r"):
                child = "lowerarm_r" if b == "upperarm_r" else "hand_r"
                cur = _norm(_qrot(cr, loc[child][1]))       # this bone's direction now (towards its child)
                i = 3 if b == "upperarm_r" else 4
                d0 = _norm(k0[i]) if k0[i] else cur
                d1 = _norm(k1[i]) if k1[i] else cur
                want = _norm(tuple(x + (y - x) * a for x, y in zip(d0, d1)))
                cr = _qmul(_qbetween(cur, want), cr)
            if b in edit:
                nl = _qmul(_qinv(pr), cr)
                keys[b][0].append(unreal.Vector(*lp))
                keys[b][1].append(unreal.Quat(*nl))
                keys[b][2].append(loc[b][2])
            comp[b] = (cr, cp)
            parent = (cr, cp)
    ctrl = seq.get_editor_property("controller")
    ctrl.open_bracket(unreal.Text("AS_Throw keys"), False)
    for b in edit:
        ctrl.set_bone_track_keys(b, keys[b][0], keys[b][1], keys[b][2], False)
    ctrl.close_bracket(False)
    hmlib.save(dst)
    for t in (0.0, 0.22, 0.36, 0.52):
        tr = unreal.AnimSequenceService.get_bone_transform_at_time(dst, "hand_r", t, True)
        tr = tr[1] if isinstance(tr, tuple) else tr
        print("AS_Throw hand_r t=%.2f (%.0f, %.0f, %.0f)" % (t, tr.translation.x, tr.translation.y, tr.translation.z))
    AM = unreal.AnimMontageService
    mpath = ANIM + "/AM_Throw"
    if not EAL.does_asset_exist(mpath):
        print("montage", AM.create_montage_from_animation(dst, ANIM, "AM_Throw"))
    print("slot", AM.set_slot_name(mpath, 0, "UpperBody"))   # the bare slot name, as the ABP slot node uses it
    print("end", AM.set_segment_end_position(mpath, 0, 0, THROW_LEN))
    AM.set_blend_in(mpath, 0.08)
    AM.set_blend_out(mpath, 0.2)
    print("AM_Throw", AM.get_montage_length(mpath), [str(s) for s in AM.get_all_used_slot_names(mpath)])
    hmlib.save(mpath)


def step_upper():
    """ABP_Hollow: Locomotion -> cache; DefaultSlot (full body) -> Layered blend per bone (spine_01 and up)
    with an UpperBody slot -> Output. The throw plays on UpperBody, so the legs keep walking or running."""
    AG = unreal.AnimGraphService
    path = ANIM + "/ABP_Hollow"
    g = "AnimGraph"
    sm_id = None
    for m in AG.list_state_machines(path):
        if m.machine_name.startswith("Locomotion"):
            sm_id = getattr(m, "node_id", None) or getattr(m, "node_guid", None)
    for n in hmlib.nodes_of(path, g):
        if any(k in n.node_type for k in ("Slot", "LayeredBoneBlend", "SaveCachedPose", "UseCachedPose")):
            unreal.BlueprintService.delete_node(path, g, n.node_id)
    save = AG.add_save_cached_pose(path, g, "Loco", -450.0, 0.0)
    use1 = AG.add_use_cached_pose(path, g, "Loco", -350.0, -150.0)
    use2 = AG.add_use_cached_pose(path, g, "Loco", -350.0, 150.0)
    full = AG.add_slot_node(path, g, "DefaultSlot", -150.0, -150.0)
    upper = AG.add_slot_node(path, g, "UpperBody", -150.0, 150.0)
    lb = AG.add_layered_blend(path, g, 100.0, 0.0)
    print("sm->cache", AG.connect_anim_nodes(path, g, sm_id, "Pose", save, "Pose"))
    print("use1->full", AG.connect_anim_nodes(path, g, use1, "Pose", full, "Source"))
    print("use2->upper", AG.connect_anim_nodes(path, g, use2, "Pose", upper, "Source"))
    print("full->base", AG.connect_anim_nodes(path, g, full, "Pose", lb, "BasePose"))
    print("upper->blend", AG.connect_anim_nodes(path, g, upper, "Pose", lb, "BlendPoses_0"))
    print("lb->out", AG.connect_to_output_pose(path, g, lb, "Pose"))
    # the filter lives in the node's inner struct: "Node" takes it, "LayerSetup" / "Node.LayerSetup" do not
    print("filter", unreal.BlueprintService.configure_node(
        path, g, lb, "Node", '(LayerSetup=((BranchFilters=((BoneName="spine_01",BlendDepth=0)))))'))
    hmlib.compile_bp(path)


STEPS = {"input": step_input, "abp": step_abp, "wire": step_abp_wire, "montages": step_montages,
         "throw": step_throw, "upper": step_upper}


def main():
    for s in (globals().get("HM_STEPS") or []):
        STEPS[s]()


main()
