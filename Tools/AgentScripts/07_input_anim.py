"""Layer 3a - Enhanced Input assets and the shared character AnimBP. Steps: input abp montages."""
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


STEPS = {"input": step_input, "abp": step_abp, "wire": step_abp_wire, "montages": step_montages}


def main():
    for s in (globals().get("HM_STEPS") or []):
        STEPS[s]()


main()
