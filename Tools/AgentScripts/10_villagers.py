"""Layer 6 - villagers + Smart Objects.
SOD_Field / SOD_Anvil / SOD_Well / SOD_MarketBench / SOD_InnBench (Gameplay Behavior BP_GB_UseSlot with a
BP_GBC_UseSlot config: looping montage + facing),
BP_SO_* actors (SmartObjectComponent + simple meshes), BP_NavAnchor (static navigation invoker),
BB_Villager, BT_Villager + BTS_VillagerSchedule + BTS_VillagerSocial, AIC_Villager (hearing),
BP_Villager + BP_Mira, placement (6 villagers + Mira, Smart Objects, nav anchors, the market spot).

Steps (resumable driver): behavior sod assets soactors bb sigs pawn aic nodes bt place (+ defaults)
Create assets with PIE stopped: an asset made while PIE runs is not found by the Blueprint tools until it ends.
Every step is a list of small jobs so one editor call stays inside the 30 s Python limit. Idempotent.

Activity numbers follow E_VillagerActivity: 0 Work, 1 Market, 2 Inn, 3 Home, 4 Flee.
Job numbers follow E_VillagerJob: 0 Farmer, 1 Smith, 2 WaterCarrier, 3 Vendor.
"""
import importlib
import math
import sys
import uuid

AGENT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)
import unreal  # noqa: E402
import hmlib  # noqa: E402
import dsl  # noqa: E402
import hm_data  # noqa: E402
import hm_world  # noqa: E402
import aibuild as ab  # noqa: E402
for _m in (hmlib, dsl, hm_data, hm_world, ab):
    importlib.reload(_m)
N = ab.N

BS = unreal.BlueprintService
CH = "/Game/Hollowmere/Characters"
CORE = "/Game/Hollowmere/Core"
DATA = "/Game/Hollowmere/Data"
ANIM = "/Game/Hollowmere/Anim"
MAT = "/Game/Hollowmere/Materials"
WORLD = "/Game/Hollowmere/World"
AI = "/Game/Hollowmere/AI"
SO = AI + "/SmartObjects"
VD = AI + "/Villager"
DA = DATA + "/DA_AITuning.DA_AITuning"

BB = VD + "/BB_Villager"
BT = VD + "/BT_Villager"
AIC = VD + "/AIC_Villager"
BASE = CH + "/BP_HMCharacter"
VILLAGER = CH + "/BP_Villager"
MIRA = CH + "/BP_Mira"
ANCHOR = WORLD + "/BP_NavAnchor"
TOD = CORE + "/BP_TimeOfDay"


def cpath(p):
    return p + "." + p.rsplit("/", 1)[-1] + "_C"


CHAR_C, VILLAGER_C, MIRA_C, AIC_C, TOD_C, ANCHOR_C = map(cpath, (BASE, VILLAGER, MIRA, AIC, TOD, ANCHOR))

NODES = {"BTS_VillagerSchedule": "/Script/AIModule.BTService_BlueprintBase",
         "BTS_VillagerSocial": "/Script/AIModule.BTService_BlueprintBase"}
ACTIVITIES = hm_data.ENUMS["E_VillagerActivity"]  # Work Market Inn Home Flee
SQUARE = (-280.0, 180.0)  # village square centre (m), same as 05_world_place.VILLAGE_SQ


def node(n):
    return VD + "/" + n


def exists(p):
    return unreal.EditorAssetLibrary.does_asset_exist(p)


def tune(n):
    return float(unreal.load_asset(DA).get_editor_property(n))


# ----------------------------------------------------------------------------- small helpers (as in 09)
def write(bp, graph_name, code):
    err = dsl.write(bp, graph_name, code)
    print("DSL", bp.rsplit("/", 1)[-1], graph_name, "->", "ok" if err is None else err)
    return err is None


def F(bp, name, code):
    """Job: (re)write one function body (signature created by the sigs step)."""
    def job():
        hmlib.wipe(bp, name)
        write(bp, name, code)
    return job


def O(bp, name, code):
    """Job: override a parent Blueprint function, then write its body."""
    def job():
        if not [g for g in dsl.graphs(bp) if g.endswith(":" + name)]:
            BS.override_function(bp, name)
        hmlib.wipe(bp, name)
        write(bp, name, code)
    return job


def EG(bp, code):
    def job():
        hmlib.wipe(bp, "EventGraph", keep=())
        write(bp, "EventGraph", code)
    return job


def CMP(bp, quiet=False):
    return lambda: hmlib.compile_bp(bp, quiet=quiet)


def _setp(obj, names, value):
    """set_editor_property under the first name that works (C++ name or Python snake_case)."""
    for n in names:
        try:
            obj.set_editor_property(n, value)
            return True
        except Exception:  # noqa
            continue
    print("  !! property", names, "on", obj.get_class().get_name())
    return False


def tag_container(tag):
    tc = unreal.GameplayTagContainer()
    tc.import_text('(GameplayTags=((TagName="%s")))' % tag)
    return tc


def tag_query_text(tag):
    """FGameplayTagQuery text 'match any of {tag}' for BTTask_FindAndUseGameplayBehaviorSmartObject."""
    return unreal.GameplayTagLibrary.make_gameplay_tag_query_match_any_tags(tag_container(tag)).export_text()


# ----------------------------------------------------------------------------- Smart Object definitions
# name: (activity tag, montage, play rate, face forward, slots [(x cm, y cm, yaw)] in the owning actor's space)
# The montage loops until BT_Villager's TimeLimit ends the use and releases the slot, so villagers rotate
# between slots instead of holding one all day. face forward: the user looks where the object looks (bench:
# out over the square) instead of at the object (field basket, anvil, well).
SODS = {
    "SOD_Field": ("SO.Field", "AM_WorkCrouch", 1.0, False, [(-300.0, -150.0, 90.0), (300.0, 150.0, -90.0)]),
    "SOD_Anvil": ("SO.Anvil", "AM_Hammer", 0.8, False, [(-95.0, 0.0, 0.0)]),
    "SOD_Well": ("SO.Well", "AM_Hammer", 0.5, False, [(-140.0, 0.0, 0.0)]),
    "SOD_MarketBench": ("SO.Market", "AM_Idle", 1.0, True, [(75.0, -90.0, 0.0), (75.0, 0.0, 0.0), (75.0, 90.0, 0.0)]),
    "SOD_InnBench": ("SO.Inn", "AM_Idle", 1.0, True, [(75.0, -90.0, 0.0), (75.0, 0.0, 0.0), (75.0, 90.0, 0.0)]),
}

# ----------------------------------------------------------------------------- custom gameplay behavior
# The engine's GameplayBehavior_AnimationBased returned at once without playing anything here (direct
# PlayAnimMontage worked), so every claim was released in the same frame and re-claimed three frames later
# (debug.md). BP_GB_UseSlot does the job in Blueprint: play the config's montage, loop its section onto itself,
# face the object, and stop the montage in OnFinished (BT TimeLimit, flee or schedule change abort the use).
GB = SO + "/BP_GB_UseSlot"
GBC = SO + "/BP_GBC_UseSlot"
GB_C = GB + ".BP_GB_UseSlot_C"
GBC_C = GBC + ".BP_GBC_UseSlot_C"


def make_behavior():
    hmlib.ensure_dirs(SO)
    hmlib.create_bp(GB, "/Script/GameplayBehaviorsModule.GameplayBehavior")
    hmlib.create_bp(GBC, "/Script/GameplayBehaviorsModule.GameplayBehaviorConfig")
    hmlib.var(GBC, "Montage", "AnimMontage", editable=True, category="Use")
    hmlib.var(GBC, "PlayRate", "float", "1.0", editable=True, category="Use")
    hmlib.var(GBC, "FaceForward", "bool", "false", editable=True, category="Use")
    hmlib.compile_bp(GB, quiet=True)
    hmlib.compile_bp(GBC, quiet=True)
    # BehaviorClass is EditDefaultsOnly: set on the config class defaults, every instance inherits it
    hmlib.set_cdo(GBC, "BehaviorClass", GB_C)
    hmlib.compile_bp(GBC, quiet=True)
    got = unreal.get_default_object(hmlib.resolve_class(GBC_C)).get_editor_property("BehaviorClass")
    print("BP_GBC_UseSlot BehaviorClass:", got.get_name() if got else None)


def behavior_graph():
    hmlib.wipe(GB, "EventGraph", keep=())
    write(GB, "EventGraph", """(event GameplayBehavior|EventOnTriggeredCharacter (Avatar Config SmartObjectOwner)
  (bind c (Utilities|Casting|CastToBP_GBC_UseSlot :Object Config)
    (:then
      (bind m (Class|BPGBCUseSlot|GetMontage :self c))
      (Animation|PlayAnimMontage :self Avatar :AnimMontage m :InPlayRate (Class|BPGBCUseSlot|GetPlayRate :self c))
      ; loop: the current section's next section is itself, so the montage runs until OnFinished stops it
      (bind ai (Components|SkeletalMesh|GetAnimInstance :self (Class|Character|GetMesh :self Avatar)))
      (bind sec (Animation|Montage|MontageGetCurrentSection :self ai :Montage m))
      (Animation|Montage|MontageSetNextSection :self ai :SectionNameToChange sec :NextSection sec :Montage m)
      (Utilities|IsValid SmartObjectOwner
        (:"Is Valid"
          (bind look (Math|Rotator|FindLookatRotation :Start (Transformation|GetActorLocation :self Avatar) :Target (Transformation|GetActorLocation :self SmartObjectOwner)))
          (bind fwd (Transformation|GetActorRotation :self SmartObjectOwner))
          (if (Class|BPGBCUseSlot|GetFaceForward :self c)
            (Transformation|SetActorRotation :self Avatar :NewRotation (Math|Rotator|MakeRotator :Roll 0.0 :Pitch 0.0 :Yaw (.yaw fwd))))
          (if (not (Class|BPGBCUseSlot|GetFaceForward :self c))
            (Transformation|SetActorRotation :self Avatar :NewRotation (Math|Rotator|MakeRotator :Roll 0.0 :Pitch 0.0 :Yaw (.yaw look)))))
        (:"Is Not Valid")))
    (:CastFailed)))
(event GameplayBehavior|EventOnFinishedCharacter (Avatar bInterrupted)
  (Animation|StopAnimMontage :self Avatar))""")
    hmlib.compile_bp(GB)


def sod_job(name):
    def job():
        tag, montage, rate, face, slots = SODS[name]
        path = SO + "/" + name
        hmlib.ensure_dirs(SO)
        if exists(path):  # rewrite in place: deleting would null the actors' DefinitionRef
            sod = unreal.load_asset(path)
        else:
            sod = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
                name, SO, unreal.SmartObjectDefinition, unreal.SmartObjectDefinitionFactory())
        behcls = unreal.load_class(
            None, "/Script/GameplayBehaviorSmartObjectsModule.GameplayBehaviorSmartObjectBehaviorDefinition")
        beh = unreal.new_object(behcls, sod)
        cfg = unreal.new_object(hmlib.resolve_class(GBC_C), beh)
        cfg.set_editor_property("Montage", unreal.load_asset(ANIM + "/" + montage))
        cfg.set_editor_property("PlayRate", rate)
        cfg.set_editor_property("FaceForward", face)
        _setp(beh, ("GameplayBehaviorConfig", "gameplay_behavior_config"), cfg)
        sod.set_editor_property("default_behavior_definitions", [beh])
        out = []
        for i, (x, y, yaw) in enumerate(slots):
            s = unreal.SmartObjectSlotDefinition()
            # slot fields cannot be set one by one from Python ("cannot be edited on instances"): import the
            # whole struct. Fixed IDs keep slot references stable when the script runs again.
            gid = uuid.uuid5(uuid.NAMESPACE_URL, "hollowmere/%s/slot%d" % (name, i)).hex.upper()
            s.import_text('(Name="Slot%d",Offset=(X=%.1f,Y=%.1f,Z=0.0),Rotation=(Pitch=0.0,Yaw=%.1f,Roll=0.0),'
                          'bEnabled=True,ID=%s)' % (i, x, y, yaw, gid))
            out.append(s)
        sod.set_editor_property("slots", out)
        sod.set_editor_property("activity_tags", tag_container(tag))
        unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
        got = sod.get_editor_property("slots")
        cfg2 = sod.get_editor_property("default_behavior_definitions")[0].get_editor_property("GameplayBehaviorConfig")
        print("SOD", name, "slots", len(got), "| tags", sod.get_editor_property("activity_tags").export_text(),
              "| config", cfg2.get_class().get_name(), "montage", cfg2.get_editor_property("Montage").get_name(),
              "rate", cfg2.get_editor_property("PlayRate"), "face fwd", cfg2.get_editor_property("FaceForward"))
    return job


# ----------------------------------------------------------------------------- Smart Object actors
BENCH = [("Seat", "Cube", (0, 0, 45), (0.5, 2.6, 0.12), "MI_Wood", True),
         ("LegL", "Cube", (0, -110, 20), (0.4, 0.12, 0.4), "MI_Wood", True),
         ("LegR", "Cube", (0, 110, 20), (0.4, 0.12, 0.4), "MI_Wood", True)]
SO_ACTORS = {  # bp: (definition, [(component, shape, location cm, scale, material, collide)])
    "BP_SO_Field": ("SOD_Field", [("Basket", "Cylinder", (0, 0, 25), (0.6, 0.6, 0.5), "MI_Wood", False)]),
    "BP_SO_Anvil": ("SOD_Anvil", [("Stump", "Cylinder", (0, 0, 30), (0.6, 0.6, 0.6), "MI_Wood", True),
                                  ("Anvil", "Cube", (0, 0, 72), (0.75, 0.3, 0.25), "MI_DarkStone", True)]),
    "BP_SO_Well": ("SOD_Well", [("Ring", "Cylinder", (0, 0, 45), (1.6, 1.6, 0.9), "MI_Stone", True),
                                ("Water", "Cylinder", (0, 0, 86), (1.3, 1.3, 0.05), "MI_Water", False),
                                ("PostL", "Cube", (0, -75, 150), (0.15, 0.15, 2.1), "MI_Wood", True),
                                ("PostR", "Cube", (0, 75, 150), (0.15, 0.15, 2.1), "MI_Wood", True),
                                ("Beam", "Cube", (0, 0, 250), (0.15, 1.7, 0.15), "MI_Wood", False)]),
    "BP_SO_MarketBench": ("SOD_MarketBench", BENCH),
    "BP_SO_InnBench": ("SOD_InnBench", BENCH),
}


def component_template(bp, cls):
    b = hmlib.load(bp)
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    for h in sds.k2_gather_subobject_data_for_blueprint(b):
        o = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h))
        if isinstance(o, cls):
            return b, o
    return b, None


def so_actor_job(name):
    def job():
        sod_name, parts = SO_ACTORS[name]
        bp = SO + "/" + name
        hmlib.create_bp(bp, "/Script/Engine.Actor")
        hmlib.comp(bp, "SmartObjectComponent", "SmartObject")
        for cname, mesh, loc, scale, mat, collide in parts:
            hmlib.comp(bp, "StaticMeshComponent", cname)
            hmlib.cprop(bp, cname, "StaticMesh", "/Engine/BasicShapes/%s.%s" % (mesh, mesh))
            hmlib.cprop(bp, cname, "RelativeLocation", "(X=%.1f,Y=%.1f,Z=%.1f)" % loc)
            hmlib.cprop(bp, cname, "RelativeScale3D", "(X=%.3f,Y=%.3f,Z=%.3f)" % scale)
            hmlib.cprop(bp, cname, "OverrideMaterials", "(%s/%s.%s)" % (MAT, mat, mat))
            if not collide:
                hmlib.collision(bp, cname, "NoCollision")
        hmlib.compile_bp(bp, quiet=True)
        # DefinitionRef's member is protected: import the whole struct on the component template
        b, comp = component_template(bp, unreal.SmartObjectComponent)
        if comp is None:
            print("  !! no SmartObjectComponent template in", name)
            return
        ref = unreal.SmartObjectDefinitionReference()
        ref.import_text('(SmartObjectDefinition="%s/%s.%s")' % (SO, sod_name, sod_name))
        comp.modify()
        comp.set_editor_property("DefinitionRef", ref)
        unreal.BlueprintEditorLibrary.compile_blueprint(b)
        hmlib.save(bp)
        print("SO actor", name, "->", comp.get_editor_property("DefinitionRef").export_text()[:120])
    return job


# ----------------------------------------------------------------------------- assets + blackboard
def make_assets():
    hmlib.ensure_dirs(AI, SO, VD)
    for n, parent in NODES.items():
        hmlib.create_bp(node(n), parent)
    hmlib.create_bp(AIC, "/Script/AIModule.AIController")
    hmlib.create_bp(VILLAGER, CHAR_C)
    hmlib.create_bp(MIRA, VILLAGER_C)
    hmlib.create_bp(ANCHOR, "/Script/Engine.Actor")
    hmlib.comp(ANCHOR, "NavigationInvokerComponent", "Invoker")
    hmlib.cprop(ANCHOR, "Invoker", "TileGenerationRadius", "5000.0")
    hmlib.cprop(ANCHOR, "Invoker", "TileRemovalRadius", "7000.0")
    hmlib.compile_bp(ANCHOR, quiet=True)


BB_KEYS = (
    ("Activity", "Enum", "E_VillagerActivity - Work/Market/Inn/Home/Flee, chosen by BTS_VillagerSchedule"),
    ("Job", "Enum", "E_VillagerJob - picks the work Smart Object tag"),
    ("Destination", "Vector", "Where the current activity happens (work spot, square, inn or home)"),
    ("HomeLocation", "Vector", "Inside the villager's own house"),
    ("WorkLocation", "Vector", "Field / smithy / well / Mira's stall"),
    ("MarketLocation", "Vector", "The market square"),
    ("InnLocation", "Vector", "Inside the inn"),
    ("FaceLocation", "Vector", "Point faced while working without a Smart Object (Mira faces her customers)"),
    ("SlotUseTime", "Float", "DA_AITuning.SlotUseTime - one Smart Object use, then the slot is released"),
)


def make_bb():
    ab.make_bb(BB, BB_KEYS, {"Activity": DATA + "/E_VillagerActivity.E_VillagerActivity",
                             "Job": DATA + "/E_VillagerJob.E_VillagerJob"})


def ensure_bt():
    """The tree asset must exist before AIC_Villager's SetupBrain is written: a RunBehaviorTree pin that
    names a missing asset is saved empty, the controller runs nothing and BBC stays None."""
    if not exists(BT):
        print("BT created:", ab.BTS.create_behavior_tree(BT, BB) or "ok")


# ----------------------------------------------------------------------------- signatures
AIC_FUNCS = (("SetupBrain", (("P", "Pawn"),), ()),
             ("SetActivity", (("NewActivity", "int"),), ()),
             ("DestinationFor", (("A", "int"),), (("Loc", "FVector"),)),
             ("SpotLoc", (("Spot", "Actor"), ("Fallback", "FVector")), (("Loc", "FVector"),)),
             ("HandlePerception", (("Actor", "Actor"), ("Stimulus", "FAIStimulus")), ()))


def sig_pawns():
    hmlib.var(VILLAGER, "Job", "int", "0", editable=True)
    for n in ("HomeSpot", "WorkSpot", "MarketSpot", "InnSpot"):
        hmlib.var(VILLAGER, n, "Actor", editable=True)
    hmlib.func(VILLAGER, "GreetEvent", [("Dist", "float")], [("Event", "name"), ("Ok", "bool")], strict=True)
    hmlib.var(VILLAGER, "bAsleep", "bool", "false")
    hmlib.var(VILLAGER, "WakeUntil", "float", "-100.0")
    hmlib.func(VILLAGER, "SetAsleep", [("On", "bool")], strict=True)
    hmlib.func(VILLAGER, "NightRest", [("Loud", "bool")], [("Awake", "bool")], strict=True)
    hmlib.compile_bp(VILLAGER, quiet=True)
    hmlib.compile_bp(MIRA, quiet=True)


def sig_aic():
    # CurActivity, not "Activity": a variable called Activity would give its setter the same node id
    # (Class|AICVillager|SetActivity) as the SetActivity function
    for n, t, d in (("Tuning", "PDA_AITuning_C", DA), ("Villager", "BP_Villager_C", ""),
                    ("BBC", "BlackboardComponent", ""), ("TOD", "BP_TimeOfDay_C", ""),
                    ("FleeUntil", "float", "-100.0"), ("CurActivity", "int", "-1"), ("PrevActivity", "int", "-1")):
        hmlib.var(AIC, n, t, d)
    hmlib.var(AIC, "ActTags", "FGameplayTag", array=True)
    hmlib.var(AIC, "ActBarks", "name", array=True)
    hmlib.comp(AIC, "AIPerceptionComponent", "Perception")
    for f, ins, outs in AIC_FUNCS:
        hmlib.func(AIC, f, ins, outs, strict=True)
    hmlib.compile_bp(AIC, quiet=True)


def sig_nodes():
    for n in NODES:
        hmlib.var(node(n), "Tuning", "PDA_AITuning_C", DA)
    s = node("BTS_VillagerSchedule")
    hmlib.func(s, "Decide", [("C", "AIC_Villager_C")], strict=True)
    hmlib.func(s, "ActivityFor", [("Hour", "float"), ("Job", "int")], [("Act", "int")], strict=True)
    hmlib.func(s, "CatchUp", [("C", "AIC_Villager_C")], strict=True)
    hmlib.func(node("BTS_VillagerSocial"), "Social", [("C", "AIC_Villager_C")], strict=True)
    hmlib.func(node("BTS_VillagerSocial"), "Night", [("C", "AIC_Villager_C"), ("D", "float")], strict=True)
    for n in NODES:
        hmlib.compile_bp(node(n), quiet=True)


SIGS = [sig_pawns, sig_aic, sig_nodes]


# ----------------------------------------------------------------------------- pawns
def villager_defaults():
    # child Blueprints keep their own copy of every default (debug.md: the archer kept Team 2), so the
    # shared ones are written to BP_Villager AND BP_Mira
    shared = (("AIControllerClass", AIC_C), ("AutoPossessAI", "PlacedInWorldOrSpawned"), ("Team", "2"))
    own = {VILLAGER: (("SpeakerId", "Villager"), ("Job", "0"),
                      ("DisplayName", 'NSLOCTEXT("Hollowmere", "VillagerName", "Villager")')),
           MIRA: (("SpeakerId", "Mira"), ("Job", "3"), ("DisplayName", 'NSLOCTEXT("Hollowmere", "MiraName", "Mira")'),
                  ("BodyColor", "(R=0.95,G=0.80,B=0.15,A=1.0)"))}
    for bp in (VILLAGER, MIRA):
        hmlib.compile_bp(bp, quiet=True)
        for k, v in shared + own[bp]:
            hmlib.set_cdo(bp, k, v)
        hmlib.compile_bp(bp, quiet=True)
    for bp in (VILLAGER, MIRA):
        cdo = unreal.get_default_object(unreal.load_class(None, cpath(bp)))
        print("defaults", bp.rsplit("/", 1)[-1], "team", cdo.get_editor_property("Team"), "job",
              cdo.get_editor_property("Job"), "speaker", cdo.get_editor_property("SpeakerId"),
              "aic", cdo.get_editor_property("ai_controller_class").get_name())


PAWN_JOBS = [
    O(VILLAGER, "OnSetup", """(fn OnSetup ()
  (set! WalkSpeed T.VillagerWalkSpeed)
  (set! RunSpeed T.VillagerRunSpeed)
  (CallFunction|SetRunning :Run false))"""),

    # BP_Mira overrides this (11_shop.py): "welcome" while the shop is open, "closed" within 5 m otherwise
    F(VILLAGER, "GreetEvent", """(fn GreetEvent (Dist)
  (return "Bark.Greet" (< Dist T.GreetRange)))"""),

    # lying on the floor: the mesh (feet at Z -90, facing +Y) is rolled onto its back and moved half a body
    # length back, so the body lies along the villager's facing, centred on the capsule
    F(VILLAGER, "SetAsleep", """(fn SetAsleep (On)
  (if (== On @bAsleep)
    (return))
  (set! bAsleep On)
  (if On
    (Transformation|SetRelativeLocation :self @Character:Mesh :NewLocation (Math|Vector|MakeVector SLEEP_X 0.0 SLEEP_Z))
    (Transformation|SetRelativeRotation :self @Character:Mesh :NewRotation (Math|Rotator|MakeRotator :Roll SLEEP_ROLL :Pitch 0.0 :Yaw -90.0))
    (else
      (Transformation|SetRelativeLocation :self @Character:Mesh :NewLocation (Math|Vector|MakeVector 0.0 0.0 -90.0))
      (Transformation|SetRelativeRotation :self @Character:Mesh :NewRotation (Math|Rotator|MakeRotator :Roll 0.0 :Pitch 0.0 :Yaw -90.0)))))"""
      .replace("SLEEP_X", "-85.0").replace("SLEEP_Z", "-78.0").replace("SLEEP_ROLL", "90.0")),

    # called by BTS_VillagerSocial while the villager is at home at night. Loud = the player jumps nearby:
    # wake up for VillagerWakeTime seconds and complain; otherwise fall asleep again once that time is over
    F(VILLAGER, "NightRest", """(fn NightRest (Loud)
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (if Loud
    (set! WakeUntil (+ now T.VillagerWakeTime)))
  (bind awake (< now @WakeUntil))
  (CallFunction|SetAsleep :On (not awake))
  (if Loud
    (CallFunction|Say :EventName "Bark.Villager.WokenUp" :Cooldown T.VillagerWokenBarkCooldown))
  (return awake))"""),
    CMP(VILLAGER),
    CMP(MIRA),
    villager_defaults,
]


# ----------------------------------------------------------------------------- controller
def aic_glue():
    """OnTargetPerceptionUpdated (component bound event) -> HandlePerception, built node by node."""
    bp, g = AIC, "EventGraph"
    ev = BS.create_component_bound_event(bp, g, "Perception", "OnTargetPerceptionUpdated", 0.0, 400.0)
    call = BS.create_node_by_key(bp, g, "FUNC AIC_Villager_C::HandlePerception", 420.0, 400.0)
    if not ev or not call:
        print("  !! glue node failed", ev, call)
        return
    for a, b in (("then", "execute"), ("Actor", "Actor"), ("Stimulus", "Stimulus")):
        if not BS.connect_nodes(bp, g, ev, a, call, b):
            print("  !! connect", a, "->", b)
    print("perception glue ok")


def perception_config():
    """Villagers only HEAR (combat noises); the radius comes from DA_AITuning.CombatHearingRange."""
    b, comp = component_template(AIC, unreal.AIPerceptionComponent)
    if comp is None:
        print("  !! no perception template")
        return
    aff = unreal.AISenseAffiliationFilter()
    for f in ("detect_enemies", "detect_neutrals", "detect_friendlies"):
        aff.set_editor_property(f, True)
    hearing = unreal.new_object(unreal.AISenseConfig_Hearing, comp)
    hearing.set_editor_property("hearing_range", tune("CombatHearingRange"))
    hearing.set_editor_property("detection_by_affiliation", aff)
    hearing.set_editor_property("max_age", 3.0)
    comp.modify()
    comp.set_editor_property("senses_config", [hearing])
    comp.set_editor_property("dominant_sense", unreal.AISense_Hearing.static_class())
    unreal.BlueprintEditorLibrary.compile_blueprint(b)
    hmlib.save(AIC)
    print("villager perception:", [type(s).__name__ for s in comp.get_editor_property("senses_config")],
          "hearing r =", hearing.get_editor_property("hearing_range"))


def aic_defaults():
    # paths prefer roads: NQF_PreferRoad (04_world_bps.py "filter") makes grass cost more than road
    hmlib.set_cdo(AIC, "DefaultNavigationFilterClass", "/Game/Hollowmere/World/NQF_PreferRoad.NQF_PreferRoad_C")
    hmlib.set_cdo(AIC, "ActTags", "(%s)" % ",".join('(TagName="AI.Villager.%s")' % a for a in ACTIVITIES))
    hmlib.set_cdo(AIC, "ActBarks", "(%s)" % ",".join('"Bark.%s"' % a for a in ACTIVITIES))
    cdo = unreal.get_default_object(hmlib.resolve_class(AIC_C))
    print("ActTags:", [str(x) for x in cdo.get_editor_property("ActTags")],
          "ActBarks:", [str(x) for x in cdo.get_editor_property("ActBarks")])


AIC_JOBS = [
    F(AIC, "SpotLoc", """(fn SpotLoc (Spot Fallback)
  (Utilities|IsValid Spot
    (:"Is Valid"
      (return (Transformation|GetActorLocation :self Spot)))
    (:"Is Not Valid"
      (return Fallback))))"""),

    # The blackboard is filled BEFORE the tree starts: BTS_VillagerSchedule ticks on search start and calls
    # SetActivity at once, which needs BBC (with RunBehaviorTree first, BBC was still None at that moment).
    # The tree starts in Home with Destination = home; the service then picks the real activity (CurActivity
    # stays -1 here, so that first change does not bark).
    F(AIC, "SetupBrain", """(fn SetupBrain (P)
  (bind v (Utilities|Casting|CastToBP_Villager :Object P)
    (:then
      (set! Villager v)
      (set! TOD (Actor|GetActorOfClass :ActorClass "%(tod)s"))
      (bind (bbc used) (AI|UseBlackboard :BlackboardAsset "%(bb)s"))
      (set! BBC bbc)
      (bind home (CallFunction|SpotLoc :Spot (Class|BPVillager|GetHomeSpot :self v) :Fallback (Transformation|GetActorLocation :self v)))
      (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "HomeLocation" :VectorValue home)
      (bind work (CallFunction|SpotLoc :Spot (Class|BPVillager|GetWorkSpot :self v) :Fallback home))
      (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "WorkLocation" :VectorValue work)
      (bind market (CallFunction|SpotLoc :Spot (Class|BPVillager|GetMarketSpot :self v) :Fallback home))
      (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "MarketLocation" :VectorValue market)
      (bind inn (CallFunction|SpotLoc :Spot (Class|BPVillager|GetInnSpot :self v) :Fallback home))
      (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "InnLocation" :VectorValue inn)
      (bind ws (Class|BPVillager|GetWorkSpot :self v))
      (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "FaceLocation"
         :VectorValue (+ work (* (Transformation|GetActorForwardVector :self ws) 300.0)))
      (AI|Components|Blackboard|SetValueasEnum :self @BBC :KeyName "Job" :EnumValue (Math|Conversions|ToByte(Integer) (Class|BPVillager|GetJob :self v)))
      (AI|Components|Blackboard|SetValueasFloat :self @BBC :KeyName "SlotUseTime" :FloatValue T.SlotUseTime)
      (AI|Components|Blackboard|SetValueasEnum :self @BBC :KeyName "Activity" :EnumValue 3)
      (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "Destination" :VectorValue home)
      (AI|RunBehaviorTree :BTAsset "%(bt)s"))
    (:CastFailed)))""" % {"tod": TOD_C, "bt": BT + "." + BT.rsplit("/", 1)[-1], "bb": BB + "." + BB.rsplit("/", 1)[-1]}),

    F(AIC, "DestinationFor", """(fn DestinationFor (A)
  (if (== A 0)
    (return (AI|Components|Blackboard|GetValueasVector :self @BBC :KeyName "WorkLocation")))
  (if (== A 1)
    (return (AI|Components|Blackboard|GetValueasVector :self @BBC :KeyName "MarketLocation")))
  (if (== A 2)
    (return (AI|Components|Blackboard|GetValueasVector :self @BBC :KeyName "InnLocation")))
  (return (AI|Components|Blackboard|GetValueasVector :self @BBC :KeyName "HomeLocation")))"""),

    F(AIC, "SetActivity", """(fn SetActivity (NewActivity)
  (if (== NewActivity @CurActivity)
    (return))
  (set! PrevActivity @CurActivity)
  (set! CurActivity NewActivity)
  (AI|Components|Blackboard|SetValueasEnum :self @BBC :KeyName "Activity" :EnumValue (Math|Conversions|ToByte(Integer) NewActivity))
  (bind dest (CallFunction|DestinationFor :A NewActivity))
  (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "Destination" :VectorValue dest)
  (Class|BPHMCharacter|SetAIState :self @Villager :Tag (Utilities|Array|Get(acopy) @ActTags NewActivity))
  (Class|BPHMCharacter|SetRunning :self @Villager :Run (== NewActivity 4))
  (if (< @PrevActivity 0)
    (return))
  (if (== @PrevActivity 4)
    (Class|BPHMCharacter|Say :self @Villager :EventName "Bark.Safe" :Cooldown 5.0)
    (return))
  (Class|BPHMCharacter|Say :self @Villager :EventName (Utilities|Array|Get(acopy) @ActBarks NewActivity) :Cooldown 5.0))"""),

    # any fight within hearing range (player swings, arrows, hits all report a "Combat" noise) sends the
    # villager home; every new combat noise pushes the end of the flight QuietTimeToReturn further away
    F(AIC, "HandlePerception", """(fn HandlePerception (Actor Stimulus)
  (bind (age expAge strength loc recv tag sensed) (Utilities|Struct|BreakAIStimulus Stimulus))
  (if (and sensed (== tag "Combat"))
    (set! FleeUntil (+ (Utilities|Time|GetGameTimeinSeconds) T.QuietTimeToReturn))
    (CallFunction|SetActivity :NewActivity 4)))"""),

    EG(AIC, """(event EventOnPossess (PossessedPawn)
  (CallFunction|SetupBrain :P PossessedPawn))"""),
    aic_glue,
    CMP(AIC),
    aic_defaults,
    perception_config,
]


# ----------------------------------------------------------------------------- custom BT services
NODE_JOBS = [
    EG(node("BTS_VillagerSchedule"), """(event AI|EventReceiveTickAI (OwnerController ControlledPawn DeltaSeconds)
  (bind c (Utilities|Casting|CastToAIC_Villager :Object OwnerController)
    (:then
      (CallFunction|Decide :C c))
    (:CastFailed)))"""),

    # hour bands from DA_AITuning; Mira (Vendor) keeps the shop's opening hours (leaving home ShopCommuteLead
    # hours early, so she is at the stall when it opens) and goes to the inn after
    F(node("BTS_VillagerSchedule"), "ActivityFor", """(fn ActivityFor (Hour Job)
  (if (== Job 3)
    (if (and (>= Hour (- T.ShopOpenHour T.ShopCommuteLead)) (< Hour T.ShopCloseHour))
      (return 0))
    (if (and (>= Hour T.ShopCloseHour) (< Hour T.HomeStartHour))
      (return 2))
    (return 3))
  (if (< Hour T.WorkStartHour)
    (return 3))
  (if (< Hour T.MarketStartHour)
    (return 0))
  (if (< Hour T.MarketEndHour)
    (return 1))
  (if (< Hour T.InnStartHour)
    (return 0))
  (if (< Hour T.HomeStartHour)
    (return 2))
  (return 3))"""),

    # AI LOD: the farm is ~300 m from the village, a 6-game-hour walk at villager speed (12-minute days).
    # A villager nobody can see, far from the player AND from where it should be, is moved there at once.
    F(node("BTS_VillagerSchedule"), "CatchUp", """(fn CatchUp (C)
  (bind v (Class|AICVillager|GetVillager :self C))
  (bind here (Transformation|GetActorLocation :self v))
  (bind dest (AI|Components|Blackboard|GetValueasVector :self (Class|AICVillager|GetBBC :self C) :KeyName "Destination"))
  (if (< (Math|Vector|Distance(Vector) here dest) T.CatchUpDistance)
    (return))
  (bind pl (Transformation|GetActorLocation :self (Game|GetPlayerPawn :PlayerIndex 0)))
  (if (or (< (Math|Vector|Distance(Vector) here pl) T.CatchUpPlayerDistance)
          (< (Math|Vector|Distance(Vector) dest pl) T.CatchUpPlayerDistance))
    (return))
  (if (Rendering|WasActorRecentlyRendered :self v :Tolerance 1.0)
    (return))
  (bind (pt ok) (AI|Navigation|GetRandomReachablePointinRadius :Origin dest :Radius 300.0))
  (if (not ok)
    (return))
  (AI|Navigation|StopMovement :self C)
  (Transformation|Teleport :self v :DestLocation (+ pt (Math|Vector|MakeVector 0.0 0.0 95.0))
     :DestRotation (Transformation|GetActorRotation :self v)))"""),

    F(node("BTS_VillagerSchedule"), "Decide", """(fn Decide (C)
  (bind v (Class|AICVillager|GetVillager :self C))
  (if (< (Utilities|Time|GetGameTimeinSeconds) (Class|AICVillager|GetFleeUntil :self C))
    (Class|AICVillager|SetActivity :self C :NewActivity 4)
    (return))
  (bind hour (Class|BPTimeOfDay|GetHour :self (Class|AICVillager|GetTOD :self C)))
  (bind act (CallFunction|ActivityFor :Hour hour :Job (Class|BPVillager|GetJob :self v)))
  (Class|AICVillager|SetActivity :self C :NewActivity act)
  ; the first tick runs when the tree starts, before the game mode has spawned the player pawn
  (Utilities|IsValid (Game|GetPlayerPawn :PlayerIndex 0)
    (:"Is Valid"
      (CallFunction|CatchUp :C C))
    (:"Is Not Valid")))"""),

    EG(node("BTS_VillagerSocial"), """(event AI|EventReceiveTickAI (OwnerController ControlledPawn DeltaSeconds)
  (bind c (Utilities|Casting|CastToAIC_Villager :Object OwnerController)
    (:then
      (CallFunction|Social :C c))
    (:CastFailed)))
(event AI|EventReceiveDeactivationAI (OwnerController ControlledPawn)
  (AI|ClearFocus :self OwnerController))"""),

    # look at the player only while standing still: a focused villager that walks keeps its face on the
    # player and slides sideways (the locomotion only knows forward walking)
    F(node("BTS_VillagerSocial"), "Social", """(fn Social (C)
  (bind v (Class|AICVillager|GetVillager :self C))
  (bind pp (Game|GetPlayerPawn :PlayerIndex 0))
  (bind d (Math|Vector|Distance(Vector) (Transformation|GetActorLocation :self v) (Transformation|GetActorLocation :self pp)))
  (bind act (Class|AICVillager|GetCurActivity :self C))
  (bind home (AI|Components|Blackboard|GetValueasVector :self (Class|AICVillager|GetBBC :self C) :KeyName "HomeLocation"))
  (bind atHome (and (== act 3) (< (Math|Vector|Distance(Vector) (Transformation|GetActorLocation :self v) home) T.VillagerSleepRadius)))
  ; Home is only chosen at night (HomeStartHour..WorkStartHour): at home = asleep, no look-at, no greeting
  (if (not atHome)
    (Class|BPVillager|SetAsleep :self v :On false))
  (if atHome
    (CallFunction|Night :C C :D d)
    (return))
  (bind fleeing (== act 4))
  (bind still (< (Math|Vector|VectorLength (Transformation|GetVelocity :self v)) 30.0))
  (if (and (not fleeing) (and still (< d T.LookAtRange)))
    (AI|SetFocus :self C :NewFocus pp)
    (else
      (AI|ClearFocus :self C)))
  (if fleeing
    (return))
  (bind (ev ok) (Class|BPVillager|GreetEvent :self v :Dist d))
  (if ok
    (Class|BPHMCharacter|Say :self v :EventName ev :Cooldown T.GreetCooldown)))"""),

    # asleep: no focus, no greeting. A player jumping (moving up or down faster than 1 m/s) within VillagerWakeRange wakes the villager,
    # who looks at the player and complains until NightRest lets them sleep again
    F(node("BTS_VillagerSocial"), "Night", """(fn Night (C D)
  (bind v (Class|AICVillager|GetVillager :self C))
  (bind pp (Game|GetPlayerPawn :PlayerIndex 0))
  (bind loud (and (< D T.VillagerWakeRange) (> (Math|Float|Absolute(Float) (.z (Transformation|GetVelocity :self pp))) 100.0)))
  (bind awake (Class|BPVillager|NightRest :self v :Loud loud))
  (if awake
    (AI|SetFocus :self C :NewFocus pp)
    (else
      (AI|ClearFocus :self C))))"""),
] + [CMP(node(n)) for n in NODES]


# ----------------------------------------------------------------------------- behavior tree
def use(tag, job=None):
    """Find a free slot with this activity tag, claim it, walk there, play its looping montage. The
    TimeLimit ends the use after SlotUseTime (the abort releases the claim) so slots rotate."""
    decos = [ab.time_limit(40.0, "SlotUseTime")]
    if job is not None:
        decos = [ab.bbd("Job", job, abort="None")] + decos
    return N("BTTask_FindAndUseGameplayBehaviorSmartObject", decos=decos,
             props={"ActivityRequirements": tag_query_text(tag), "Radius": "%.1f" % tune("SmartObjectSearchRadius"),
                    "ClaimPriority": "Normal"})


def stop():
    """End the gameplay behavior the last Smart Object use left running. When the BT aborts the engine use
    task (TimeLimit, flee, schedule change) it frees the slot but does not end the behavior, so the work
    montage kept playing while the villager walked away (debug.md). Every activity branch starts with this;
    ForceSuccess because the task fails when there is nothing to stop."""
    return N("BTTask_StopGameplayBehavior", "StopSlotBehavior", decos=[("BTDecorator_ForceSuccess", {}, {})])


def tree():
    return N("BTComposite_Selector", "Schedule",
             svcs=[ab.service("BTS_VillagerSchedule_C", 1.0, 0.1, tick_on_start=True),
                   ab.service("BTS_VillagerSocial_C", 0.25, 0.05)],
             kids=[
                 # combat noise nearby: run home and stay inside until QuietTimeToReturn has passed
                 N("BTComposite_Sequence", "Flee", decos=[ab.bbd("Activity", 4)],
                   kids=[stop(), ab.move("Destination", 80.0), ab.wait(3.0)]),
                 # walk to the workplace first (a long walk is a plain MoveTo, so the catch-up teleport can
                 # cut it short), then use a Smart Object of the villager's job
                 N("BTComposite_Sequence", "Work", decos=[ab.bbd("Activity", 0)],
                   kids=[stop(), ab.move("Destination", 500.0),
                         N("BTComposite_Selector", "UseWorkplace", kids=[
                             use("SO.Field", 0), use("SO.Anvil", 1), use("SO.Well", 2),
                             N("BTComposite_Sequence", "Stall", decos=[ab.bbd("Job", 3, abort="None")],
                               kids=[ab.move("WorkLocation", 40.0), ab.face("FaceLocation"), ab.wait(6.0, 2.0)]),
                             ab.wait(3.0, 1.0)])]),
                 N("BTComposite_Sequence", "Market", decos=[ab.bbd("Activity", 1)],
                   kids=[stop(), ab.move("Destination", 600.0),
                         N("BTComposite_Selector", "MarketBench", kids=[use("SO.Market"), ab.wait(3.0, 1.0)])]),
                 N("BTComposite_Sequence", "Inn", decos=[ab.bbd("Activity", 2)],
                   kids=[stop(), ab.move("Destination", 500.0),
                         N("BTComposite_Selector", "InnBench", kids=[use("SO.Inn"), ab.wait(3.0, 1.0)])]),
                 N("BTComposite_Sequence", "Home", decos=[ab.bbd("Activity", 3)],
                   kids=[stop(), ab.move("Destination", 80.0), ab.wait(5.0, 1.0)]),
                 ab.wait(1.0),
             ])


TB = ab.TreeBuilder(BT, BB, tree)


# ----------------------------------------------------------------------------- placement
def lw(cx, cy, yaw, lx, ly):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return cx + lx * c - ly * s, cy + lx * s + ly * c


def face(cx, cy, tx, ty):
    return math.degrees(math.atan2(ty - cy, tx - cx))


ANCHORS = [  # label, x, y (m), generation / removal radius (cm): navmesh along the village -> farm path
    ("NavAnchor_Village", -280.0, 180.0, 7000.0, 9000.0), ("NavAnchor_Road1", -212.0, 214.0, 5000.0, 7000.0),
    ("NavAnchor_Road2", -150.0, 228.0, 5000.0, 7000.0), ("NavAnchor_Road3", -90.0, 240.0, 6000.0, 8000.0),
    ("NavAnchor_Farm", 0.0, 255.0, 6000.0, 8000.0)]
VILLAGERS = [  # name, job, colour, work spot (actor label)
    ("Tomas", 0, (0.85, 0.42, 0.10), "Spot_Field_0"), ("Elsa", 0, (0.20, 0.60, 0.25), "Spot_Field_1"),
    ("Bram", 1, (0.50, 0.08, 0.08), "Spot_Smithy"), ("Lina", 2, (0.45, 0.20, 0.65), "SO_Well"),
    ("Oskar", 1, (0.40, 0.26, 0.13), "Spot_Smithy"), ("Wren", 0, (0.10, 0.55, 0.55), "Spot_Field_2"),
    ("Mira", 3, (0.95, 0.80, 0.15), "Spot_Shop_Mira")]
FOLDERS = ("AI/SmartObjects", "AI/Villagers", "Nav/Anchors", "Spots/Schedule")


def place():
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if str(a.get_folder_path()).startswith(FOLDERS):
            eas.destroy_actor(a)
    actors = {a.get_actor_label(): a for a in eas.get_all_level_actors()}

    def spawn(cls, label, folder, x, y, yaw=0.0, z_off=0.0):
        z = hm_world.height(x, y) * 100.0 + z_off
        a = eas.spawn_actor_from_class(cls, unreal.Vector(x * 100.0, y * 100.0, z), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw))
        a.set_actor_label(label)
        a.set_folder_path(folder)
        actors[label] = a
        return a

    so = {k: hmlib.resolve_class(cpath(SO + "/" + k)) for k in SO_ACTORS}
    for i in range(3):
        p = actors["Spot_Field_%d" % i].get_actor_location()
        spawn(so["BP_SO_Field"], "SO_Field_%d" % i, "AI/SmartObjects", p.x / 100.0, p.y / 100.0)
    smx, smy = -250.0, 196.0  # smithy shed (05_world_place); anvils in front of the forge
    syaw = face(smx, smy, *SQUARE)
    for k, ly in enumerate((-1.8, 1.8)):
        x, y = lw(smx, smy, syaw, 0.5, ly)
        spawn(so["BP_SO_Anvil"], "SO_Anvil_%d" % k, "AI/SmartObjects", x, y, syaw)
    spawn(so["BP_SO_Well"], "SO_Well", "AI/SmartObjects", -282.0, 186.0)
    for k, (x, y) in enumerate(((-288.0, 172.0), (-272.0, 190.0))):
        spawn(so["BP_SO_MarketBench"], "SO_MarketBench_%d" % k, "AI/SmartObjects", x, y, face(x, y, *SQUARE))
    ix, iy = -312.0, 150.0  # inn (05_world_place): benches along the back, slots towards the door
    iyaw = face(ix, iy, *SQUARE)
    for k, ly in enumerate((-4.5, 0.0, 4.5)):
        x, y = lw(ix, iy, iyaw, -2.0, ly)
        spawn(so["BP_SO_InnBench"], "SO_InnBench_%d" % k, "AI/SmartObjects", x, y, iyaw, z_off=10.0)
    market = spawn(unreal.TargetPoint, "Spot_Market", "Spots/Schedule", -280.0, 178.0, z_off=90.0)

    acls = hmlib.resolve_class(ANCHOR_C)
    for label, x, y, gen, rem in ANCHORS:
        a = spawn(acls, label, "Nav/Anchors", x, y, z_off=100.0)
        inv = a.get_component_by_class(unreal.NavigationInvokerComponent)
        inv.set_editor_property("tile_generation_radius", gen)
        inv.set_editor_property("tile_removal_radius", rem)

    vcls, mcls = hmlib.resolve_class(VILLAGER_C), hmlib.resolve_class(MIRA_C)
    # every villager sleeps in their own house (Spot_Home_<name>); a villager without one shares a house,
    # handed out in turn, so two (never more than needed) sleep in the same home
    homes = sorted((a for lbl, a in actors.items() if lbl.startswith("Spot_Home_")), key=lambda a: a.get_actor_label())
    shared = 0
    for name, job, col, work in VILLAGERS:
        home = actors.get("Spot_Home_" + name)
        if home is None:
            home = homes[shared % len(homes)]
            shared += 1
            print("  %s has no house: shares %s" % (name, home.get_actor_label()))
        a = eas.spawn_actor_from_class(mcls if name == "Mira" else vcls,
                                       home.get_actor_location() + unreal.Vector(0, 0, 20), home.get_actor_rotation())
        a.set_actor_label("Villager_" + name)
        a.set_folder_path("AI/Villagers")
        for prop, val in (("Job", job), ("BodyColor", unreal.LinearColor(col[0], col[1], col[2], 1.0)),
                          ("HomeSpot", home), ("WorkSpot", actors[work]), ("MarketSpot", market),
                          ("InnSpot", actors["Spot_Inn"])):
            a.set_editor_property(prop, val)
        try:
            a.set_editor_property("DisplayName", unreal.Text(name))
        except Exception:  # noqa
            a.set_editor_property("DisplayName", name)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    print("placed:", {f: len([a for a in eas.get_all_level_actors() if str(a.get_folder_path()).startswith(f)])
                      for f in FOLDERS})


STEPS = {"behavior": [make_behavior, behavior_graph], "sod": [sod_job(n) for n in SODS], "assets": [make_assets, make_bb, ensure_bt],
         "soactors": [so_actor_job(n) for n in SO_ACTORS], "bb": [make_bb], "sigs": SIGS, "pawn": PAWN_JOBS,
         "aic": AIC_JOBS, "nodes": NODE_JOBS, "bt": TB.jobs(), "place": [place], "defaults": [villager_defaults]}

hmlib.run_steps(STEPS, list(globals().get("HM_STEPS") or []))
