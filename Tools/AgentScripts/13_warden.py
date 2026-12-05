"""Layer 9 - The Warden, the boss (StateTree with utility considerations).
BP_Warden (team 1, big, invulnerable while dormant, phases 1-3, enrage, stun window x2 damage),
AIC_Warden (StateTreeAIComponent "Brain" + sight perception), ST_Warden (schema StateTreeAIComponentSchema,
context actor BP_Warden), global task STT_WardenBrain (writes distance + ready flags onto the Warden every
tick), state task STT_WardenAct (one act per state: 0 Approach, 1 Slam, 2 Charge, 3 Throw, 4 Summon, 5 Guard),
BP_BossArena (gate, wake / reset / reward), M_Telegraph (red ground telegraphs), placement in the ruins.

Utility: state "Fight" uses TrySelectChildrenWithHighestUtility. Each attack state has Float Input
considerations bound to BP_Warden properties (DistM, SlamReady, ...). The service in this editor cannot bind a
consideration to a global task output, so STT_WardenBrain writes its outputs onto the context actor and the
considerations read them there (debug.md).

Steps (resumable driver): assets sigs warden aic tasks st arena place
Every step is a list of small jobs so one editor call stays inside the 30 s Python limit. Idempotent.
Run with PIE stopped.
"""
import importlib
import math
import sys

AGENT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)
import unreal  # noqa: E402
import hmlib  # noqa: E402
import dsl  # noqa: E402
import hm_world  # noqa: E402
for _m in (hmlib, dsl, hm_world):
    importlib.reload(_m)

BS = unreal.BlueprintService
STS = unreal.StateTreeService
CH = "/Game/Hollowmere/Characters"
CORE = "/Game/Hollowmere/Core"
DATA = "/Game/Hollowmere/Data"
WORLD = "/Game/Hollowmere/World"
MAT = "/Game/Hollowmere/Materials"
ANIM = "/Game/Hollowmere/Anim"
AI = "/Game/Hollowmere/AI"
WD = AI + "/Warden"
DA = DATA + "/DA_AITuning.DA_AITuning"

WARDEN = CH + "/BP_Warden"
BASE = CH + "/BP_HMCharacter"
AIC = WD + "/AIC_Warden"
ST = WD + "/ST_Warden"
BRAIN = WD + "/STT_WardenBrain"
ACT = WD + "/STT_WardenAct"
ARENA = WORLD + "/BP_BossArena"
TELE = MAT + "/M_Telegraph"


def cpath(p):
    return p + "." + p.rsplit("/", 1)[-1] + "_C"


def objp(p):
    return p + "." + p.rsplit("/", 1)[-1]


WARDEN_C, BASE_C, AIC_C, ARENA_C = map(cpath, (WARDEN, BASE, AIC, ARENA))
BANDIT_C = cpath(CH + "/BP_Bandit")
ARCHER_C = cpath(CH + "/BP_BanditArcher")
PROJ_C = cpath(CORE + "/BP_Projectile")
SHOP_C = cpath(CORE + "/BP_Shop")

CAP_HH, CAP_R, MESH_SCALE = 130.0, 52.0, 1.45   # the Warden is ~2.6 m tall
FEET_Z = -CAP_HH + 12.0                           # telegraph meshes sit on the ground
ACTS = ("Approach", "Slam", "Charge", "Throw", "Summon", "Guard", "PhaseShift")
BOSS_TAGS = ("Phase1", "Phase2", "Phase3", "Stunned", "Enraged", "PhaseShift")   # AI.Boss.*; UpdateTag indexes them
AUDIO = "/Game/Hollowmere/Audio"
SCREAM = AUDIO + "/SW_WardenScream.SW_WardenScream"
SMASH = AUDIO + "/SW_WardenSmash.SW_WardenSmash"
AUDIO_SRC = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\Audio"

TOKENS = {"$AM": ANIM, "$CHAR_C": BASE_C, "$PROJ_C": PROJ_C, "$BANDIT_C": BANDIT_C, "$ARCHER_C": ARCHER_C,
          "$SHOP_C": SHOP_C, "$FEETZ": "%.1f" % FEET_Z, "$SCREAM": SCREAM, "$SMASH": SMASH,
          # UBrainComponent calls; the StateTreeAIComponent overrides them
          "$STARTLOGIC": "AI|Logic|StartLogic", "$STOPLOGIC": "AI|Logic|StopLogic"}


def X(code):
    for k in sorted(TOKENS, key=len, reverse=True):
        code = code.replace(k, TOKENS[k])
    return code


def exists(p):
    return unreal.EditorAssetLibrary.does_asset_exist(p)


# ----------------------------------------------------------------------------- small helpers (as in 11/12)
def write(bp, graph_name, code):
    err = dsl.write(bp, graph_name, X(code))
    print("DSL", bp.rsplit("/", 1)[-1], graph_name, "->", "ok" if err is None else err)
    return err is None


def F(bp, name, code):
    def job():
        hmlib.wipe(bp, name)
        write(bp, name, code)
    return job


def O(bp, name, code):
    def job():
        if not BS.function_exists(bp, name) or not [g for g in dsl.graphs(bp) if g.endswith(":" + name)]:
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


# ----------------------------------------------------------------------------- assets
def make_material():
    """Unlit translucent red: readable on grass, stone and at night."""
    if exists(TELE):
        return
    at = unreal.AssetToolsHelpers.get_asset_tools()
    m = at.create_asset("M_Telegraph", MAT, unreal.Material, unreal.MaterialFactoryNew())
    mel = unreal.MaterialEditingLibrary
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("two_sided", True)
    col = mel.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -500, 0)
    col.set_editor_property("parameter_name", "Color")
    col.set_editor_property("default_value", unreal.LinearColor(3.0, 0.12, 0.04, 1.0))
    mel.connect_material_property(col, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    op = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -500, 250)
    op.set_editor_property("r", 0.55)
    mel.connect_material_property(op, "", unreal.MaterialProperty.MP_OPACITY)
    mel.recompile_material(m)
    hmlib.save(TELE)
    print("CREATED:", TELE)


def make_assets():
    hmlib.ensure_dirs(AI, WD)
    make_material()
    hmlib.create_bp(WARDEN, BASE_C)
    hmlib.create_bp(AIC, "/Script/AIModule.AIController")
    for p in (BRAIN, ACT):
        hmlib.create_bp(p, "/Script/StateTreeModule.StateTreeTaskBlueprintBase")
    hmlib.create_bp(ARENA, "/Script/Engine.Actor")


def import_sounds():
    hmlib.ensure_dirs(AUDIO)
    tasks = []
    for f in ("WardenScream", "WardenSmash"):
        t = unreal.AssetImportTask()
        t.set_editor_property("filename", AUDIO_SRC + "\\" + f + ".wav")
        t.set_editor_property("destination_path", AUDIO)
        t.set_editor_property("destination_name", "SW_" + f)
        t.set_editor_property("replace_existing", True)
        t.set_editor_property("automated", True)
        t.set_editor_property("save", True)
        tasks.append(t)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    for p in (SCREAM, SMASH):
        print("sound", p, exists(p.split(".")[0]))


# ----------------------------------------------------------------------------- signatures
WARDEN_FUNCS = (("Wake", (("Who", "BP_HMCharacter_C"),), ()),
                ("ResetBoss", (), ()),
                ("SetBrain", (("Dist", "float"), ("Slam", "float"), ("Charge", "float"), ("Throw", "float"),
                              ("Summon", "float")), ()),
                ("HasTarget", (), (("Ok", "bool"),)),
                ("StartAct", (("A", "int"),), ()),
                ("UpdateAct", (("Dt", "float"),), ()),
                ("EndAct", (), ()), ("AbortAct", (), ()), ("RestoreMove", (), ()),
                ("FaceTarget", (), ()),
                ("HitArea", (("Radius", "float"), ("Damage", "float")), ()),
                ("TickSlam", (("E", "float"),), ()),
                ("TickCharge", (("E", "float"),), ()),
                ("TickThrow", (("E", "float"),), ()),
                ("AimCharge", (), ()), ("BeginRun", (), ()), ("ChargeStep", (), ()), ("EndCharge", (), ()),
                ("Stun", (), ()), ("EndStun", (), ()),
                ("ThrowRock", (), ()),
                ("SummonHelpers", (), ()), ("Enlist", (("Who", "Actor"),), ()), ("ClearSummons", (), ()),
                ("Enrage", (), ()), ("UpdateTag", (), ()), ("TickShift", (("E", "float"),), ()))

AIC_FUNCS = (("SetupBrain", (("P", "Pawn"),), ()),
             ("StartBrain", (), ()), ("StopBrain", (), ()),
             ("HandlePerception", (("Actor", "Actor"), ("Stimulus", "FAIStimulus")), ()))

ARENA_FUNCS = (("SetGate", (("Closed", "bool"),), ()),
               ("Check", (), ()),
               ("CheckPlayer", (("P", "BP_Player_C"),), ()),
               ("HasWarden", (), (("Ok", "bool"),)),
               ("StartFight", (("P", "BP_Player_C"),), ()),
               ("ResetFight", (("P", "BP_Player_C"),), ()),
               ("Finish", (("P", "BP_Player_C"),), ()))


def sig_warden():
    bp = WARDEN
    for n in ("DistM", "SlamReady", "ChargeReady", "ThrowReady", "SummonReady"):
        hmlib.var(bp, n, "float", "99.0" if n == "DistM" else "0.0")
    for n in ("ActStart", "StepAt", "NextSlam", "NextCharge", "NextThrow", "StunUntil", "ChargeStart"):
        hmlib.var(bp, n, "float", "0.0")
    for n, d in (("Phase", "1"), ("Act", "-1"), ("ActStep", "0")):
        hmlib.var(bp, n, "int", d)
    for n in ("bAwake", "bBusy", "bSummoned", "bEnraged", "bStunned", "bChargeHit", "bPhaseShift"):
        hmlib.var(bp, n, "bool", "false")
    hmlib.var(bp, "ChargeDir", "FVector", "")
    hmlib.var(bp, "Target", "BP_HMCharacter_C")
    hmlib.var(bp, "Ctrl", "AIController")
    for n, d in (("BaseColor", "(R=0.25,G=0.05,B=0.30,A=1.0)"), ("RageColor", "(R=0.85,G=0.08,B=0.05,A=1.0)"),
                 ("StunColor", "(R=0.95,G=0.80,B=0.15,A=1.0)")):
        hmlib.var(bp, n, "FLinearColor", d)
    hmlib.var(bp, "SummonSpots", "FVector", array=True, editable=True)
    hmlib.var(bp, "Summoned", "Actor", array=True)
    hmlib.var(bp, "BossTags", "FGameplayTag", array=True)
    hmlib.comp(bp, "StaticMeshComponent", "SlamRing")
    hmlib.comp(bp, "StaticMeshComponent", "ChargeLane")
    for f, ins, outs in WARDEN_FUNCS:
        hmlib.func(bp, f, ins, outs, strict=True)
    hmlib.compile_bp(bp, quiet=True)


def sig_aic():
    hmlib.var(AIC, "Warden", "BP_Warden_C")
    hmlib.comp(AIC, "StateTreeAIComponent", "Brain")
    hmlib.comp(AIC, "AIPerceptionComponent", "Perception")
    for f, ins, outs in AIC_FUNCS:
        hmlib.func(AIC, f, ins, outs, strict=True)
    hmlib.compile_bp(AIC, quiet=True)


def sig_tasks():
    # Context: bound to the tree's context actor (BP_Warden). Parameter: set per state in ST_Warden.
    for p in (BRAIN, ACT):
        hmlib.var(p, "Warden", "BP_Warden_C", editable=True, category="Context")
    hmlib.var(ACT, "Act", "int", "0", editable=True, category="Parameter")
    hmlib.func(BRAIN, "Think", (), (), strict=True)
    for p in (BRAIN, ACT):
        hmlib.compile_bp(p, quiet=True)


def sig_arena():
    bp = ARENA
    hmlib.var(bp, "Tuning", "PDA_AITuning_C", DA)
    hmlib.var(bp, "Warden", "BP_Warden_C", editable=True)
    hmlib.var(bp, "Center", "FVector", "", editable=True)
    for n in ("bFightOn", "bDone"):
        hmlib.var(bp, n, "bool", "false")
    hmlib.comp(bp, "SceneComponent", "Root")
    BS.set_root_component(bp, "Root")
    hmlib.comp(bp, "StaticMeshComponent", "Gate", "Root")
    for f, ins, outs in ARENA_FUNCS:
        hmlib.func(bp, f, ins, outs, strict=True)
    hmlib.compile_bp(bp, quiet=True)


# ----------------------------------------------------------------------------- BP_Warden
def warden_defaults():
    bp = WARDEN
    hmlib.compile_bp(bp, quiet=True)
    for k, v in (("AIControllerClass", AIC_C), ("AutoPossessAI", "PlacedInWorldOrSpawned"), ("Team", "1"),
                 ("SpeakerId", "Warden"), ("DisplayName", 'NSLOCTEXT("Hollowmere", "WardenName", "The Warden")'),
                 ("BodyColor", "(R=0.25,G=0.05,B=0.30,A=1.0)"), ("MaxHP", "600.0"), ("HP", "600.0"),
                 ("BossTags", "(%s)" % ",".join('(TagName="AI.Boss.%s")' % t for t in BOSS_TAGS))):
        hmlib.set_cdo(bp, k, v)
    for c, shape, loc, scale in (("SlamRing", "Cylinder", "(X=0.0,Y=0.0,Z=%.1f)" % FEET_Z, "(X=0.05,Y=0.05,Z=0.25)"),
                                 ("ChargeLane", "Cube", "(X=300.0,Y=0.0,Z=%.1f)" % FEET_Z, "(X=6.0,Y=2.0,Z=0.25)")):
        hmlib.cprop(bp, c, "StaticMesh", "/Engine/BasicShapes/{0}.{0}".format(shape))
        hmlib.cprop(bp, c, "OverrideMaterials", "({})".format(objp(TELE)))
        hmlib.cprop(bp, c, "RelativeLocation", loc)
        hmlib.cprop(bp, c, "RelativeScale3D", scale)
        hmlib.collision(bp, c, "NoCollision")
        hmlib.cprop(bp, c, "CastShadow", "False")
        hmlib.cprop(bp, c, "bVisible", "False")
        hmlib.cprop(bp, c, "bCanEverAffectNavigation", "False")
    hmlib.compile_bp(bp, quiet=True)


def warden_body():
    """Native components live on the class default object (set_component_property cannot reach them)."""
    bp = WARDEN
    hmlib.cdo_comp(bp, "capsule_component", capsule_half_height=CAP_HH, capsule_radius=CAP_R)
    sk = hmlib.load("/MoverExamples/Characters/Mannequins/Meshes/SKM_Manny_Simple")
    mi = hmlib.load(MAT + "/MI_Char_Warden")
    hmlib.cdo_comp(bp, "mesh", relative_location=unreal.Vector(0, 0, -CAP_HH),
                   relative_scale3d=unreal.Vector(MESH_SCALE, MESH_SCALE, MESH_SCALE),
                   override_materials=[mi] * len(sk.get_editor_property("materials")))
    hmlib.compile_bp(bp, quiet=True)
    cdo = unreal.get_default_object(hmlib.resolve_class(WARDEN_C))
    cap = cdo.get_editor_property("capsule_component")
    print("Warden body: capsule", cap.get_editor_property("capsule_half_height"), cap.get_editor_property("capsule_radius"),
          "mesh scale", cdo.get_editor_property("mesh").get_editor_property("relative_scale3d"),
          "team", cdo.get_editor_property("Team"), "aic", cdo.get_editor_property("ai_controller_class").get_name())


WARDEN_JOBS = [
    warden_defaults,
    warden_body,

    O(WARDEN, "OnSetup", """(fn OnSetup ()
  (set! MaxHP T.BossHP)
  (set! HP T.BossHP)
  (set! WalkSpeed T.BossWalkSpeed)
  (set! RunSpeed T.BossWalkSpeed)
  (set! BaseColor @BodyColor)
  (CallFunction|RestoreMove)
  (CallFunction|UpdateTag)
  (bind c (Utilities|Casting|CastToAIController :Object (Pawn|GetController))
    (:then
      (set! Ctrl c))
    (:CastFailed)))"""),

    O(WARDEN, "OnTick", """(fn OnTick (Dt)
  (if @bBusy
    (CallFunction|UpdateAct :Dt Dt)))"""),

    # dormant = untouchable (no cheese from outside the arena); stunned = vulnerable; only the player may
    # land the killing blow (Rook and stray hits leave the Warden at 1 HP - ai_design.md section 4).
    # Projectiles pass their shooter as the causer, so a player bolt counts as the player.
    O(WARDEN, "OnModifyDamage", """(fn OnModifyDamage (Damage Causer)
  (if (or (not @bAwake) @bPhaseShift)
    (return 0.0))
  (bind d (select @bStunned (* Damage T.VulnerableMultiplier) Damage))
  (bind pl (Game|GetPlayerPawn :PlayerIndex 0))
  (if (and (>= d @HP) (not (== Causer pl)))
    (return (Math|Float|Max(Float) (- @HP 1.0) 0.0)))
  (return d))"""),

    # crossing a phase line starts the phase shift (ST_Warden jumps to Fight/PhaseShift at once); the new
    # phase's effects (enrage) land with the smash. No damage is taken while it runs.
    O(WARDEN, "OnHurt", """(fn OnHurt (Damage Causer)
  (if @bPhaseShift
    (return))
  (bind r (CallFunction|HPRatio))
  (bind np (select (<= r T.BossPhase3Pct) 3 (select (<= r T.BossPhase2Pct) 2 1)))
  (if (> np @Phase)
    (set! Phase np)
    (set! bPhaseShift true)
    (CallFunction|UpdateTag)))"""),

    # the line under the boss bar: phase + what the Warden is doing
    O(WARDEN, "BossStatus", """(fn BossStatus ()
  (if @bPhaseShift
    (return (Utilities|String|Append "PHASE " (Utilities|String|Append (Utilities|String|ToString(Integer) @Phase) "  -  PHASE SHIFT!"))))
  (bind act (select @bStunned "STUNNED - hit it now!"
    (select (not @bBusy) "watching"
      (select (== @Act 0) "approaching" (select (== @Act 1) "SLAM" (select (== @Act 2) "CHARGE"
        (select (== @Act 3) "THROW" (select (== @Act 4) "SUMMON" "guarding"))))))))
  (bind ph (Utilities|String|Append "PHASE " (Utilities|String|ToString(Integer) @Phase)))
  (bind s (Utilities|String|Append ph (Utilities|String|Append "  -  " act)))
  (return (select @bEnraged (Utilities|String|Append s "  -  ENRAGED") s)))"""),

    # Say is silent once bDead is set, so the death line goes straight to the barker
    O(WARDEN, "OnDeath", """(fn OnDeath (Killer)
  (set! bAwake false)
  (CallFunction|AbortAct)
  (AI|ClearFocus :self @Ctrl)
  (Class|BPCBarker|BarkName :self @Barker :EventName "Bark.Boss.Death" :Cooldown 0.0)
  (bind c (Utilities|Casting|CastToAIC_Warden :Object @Ctrl)
    (:then
      (Class|AICWarden|StopBrain :self c)
      (CallFunction|Ragdoll))
    (:CastFailed
      (CallFunction|Ragdoll))))"""),

    F(WARDEN, "Wake", """(fn Wake (Who)
  (if @bAwake
    (return))
  (set! Target Who)
  (set! bAwake true)
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (set! NextSlam (+ now 1.0))
  (set! NextCharge (+ now 3.0))
  (set! NextThrow now)
  (AI|SetFocus :self @Ctrl :NewFocus Who)
  (CallFunction|Say :EventName "Bark.Boss.Intro" :Cooldown 0.0)
  (CallFunction|UpdateTag))"""),

    F(WARDEN, "ResetBoss", """(fn ResetBoss ()
  (set! bAwake false)
  (CallFunction|AbortAct)
  (AI|ClearFocus :self @Ctrl)
  (set! Phase 1)
  (set! bPhaseShift false)
  (set! bEnraged false)
  (set! bSummoned false)
  (set! HP @MaxHP)
  (set! WalkSpeed T.BossWalkSpeed)
  (set! RunSpeed T.BossWalkSpeed)
  (CallFunction|RestoreMove)
  (set! BodyColor @BaseColor)
  (CallFunction|ApplyTint)
  (CallFunction|ClearSummons)
  (CallFunction|UpdateTag))"""),

    F(WARDEN, "ClearSummons", """(fn ClearSummons ()
  (for a @Summoned
    (Utilities|IsValid a
      (:"Is Valid"
        (Actor|DestroyActor :self a))
      (:"Is Not Valid")))
  (Utilities|Array|Clear @Summoned))"""),

    F(WARDEN, "SetBrain", """(fn SetBrain (Dist Slam Charge Throw Summon)
  (set! DistM Dist)
  (set! SlamReady Slam)
  (set! ChargeReady Charge)
  (set! ThrowReady Throw)
  (set! SummonReady Summon))"""),

    F(WARDEN, "HasTarget", """(fn HasTarget ()
  (Utilities|IsValid @Target
    (:"Is Valid"
      (bind alive (CallFunction|IsAlive :self @Target))
      (return alive))
    (:"Is Not Valid"
      (return false))))"""),

    F(WARDEN, "UpdateTag", """(fn UpdateTag ()
  (bind i (select @bPhaseShift 5 (select @bStunned 3 (select @bEnraged 4 (- @Phase 1)))))
  (CallFunction|SetAIState :Tag (Utilities|Array|Get(acopy) @BossTags i)))"""),

    F(WARDEN, "RestoreMove", """(fn RestoreMove ()
  (CallFunction|SetRunning :Run false)
  (Class|CharacterMovementComponent|SetMaxAcceleration :self @Character:CharacterMovement :MaxAcceleration 2400.0))"""),

    # one entry point per StateTree state (STT_WardenAct.EnterState); cooldowns start here so the brain's
    # ready flag drops at once
    F(WARDEN, "StartAct", """(fn StartAct (A)
  (set! Act A)
  (set! ActStep 0)
  (set! ActStart (Utilities|Time|GetGameTimeinSeconds))
  (set! StepAt @ActStart)
  (set! bBusy true)
  (set! bChargeHit false)
  (bind ok (CallFunction|HasTarget))
  (if (and (not ok) (!= A 5))
    (set! bBusy false)
    (return))
  (if (== A 0)
    (AI|Navigation|MovetoActor :self @Ctrl :Goal @Target :AcceptanceRadius 250.0))
  (if (== A 5)
    (AI|Navigation|MovetoLocation :self @Ctrl :Dest @HomeLocation :AcceptanceRadius 80.0))
  (if (and (>= A 1) (!= A 5))
    (AI|Navigation|StopMovement :self @Ctrl)
    (CallFunction|FaceTarget))
  (if (== A 6)
    (Animation|PlayAnimMontage :AnimMontage "$AM/AM_Jump.AM_Jump" :InPlayRate 0.7)
    (Audio|PlaySound2D :Sound "$SCREAM" :VolumeMultiplier 1.0)
    (if (== @Phase 2)
      (CallFunction|Say :EventName "Bark.Boss.Phase2" :Cooldown 0.0))
    (CallFunction|UpdateTag))
  (if (== A 1)
    (set! NextSlam (+ @ActStart T.SlamCooldown))
    (Animation|PlayAnimMontage :AnimMontage "$AM/AM_Jump.AM_Jump" :InPlayRate 1.0)
    (Transformation|SetRelativeScale3D :self @SlamRing :NewScale3D (Math|Vector|MakeVector 0.05 0.05 0.25))
    (Rendering|SetVisibility :self @SlamRing :bNewVisibility true))
  (if (== A 2)
    (set! NextCharge (+ @ActStart T.ChargeCooldown))
    (CallFunction|AimCharge)
    (CallFunction|Say :EventName "Bark.Boss.Charge" :Cooldown 0.0)
    (Animation|PlayAnimMontage :AnimMontage "$AM/AM_WorkCrouch.AM_WorkCrouch" :InPlayRate 1.0))
  (if (== A 3)
    (set! NextThrow (+ @ActStart T.ThrowCooldown))
    (Animation|PlayAnimMontage :AnimMontage "$AM/AM_Hammer.AM_Hammer" :InPlayRate 1.0))
  (if (== A 4)
    (set! bSummoned true)
    (CallFunction|Say :EventName "Bark.Boss.Summon" :Cooldown 0.0)
    (Animation|PlayAnimMontage :AnimMontage "$AM/AM_Slam.AM_Slam" :InPlayRate 1.0)))"""),

    F(WARDEN, "UpdateAct", """(fn UpdateAct (Dt)
  (bind e (- (Utilities|Time|GetGameTimeinSeconds) @ActStart))
  (if (== @Act 0)
    (if (> e 1.0)
      (CallFunction|EndAct)))
  (if (== @Act 1)
    (CallFunction|TickSlam :E e))
  (if (== @Act 2)
    (CallFunction|TickCharge :E e))
  (if (== @Act 3)
    (CallFunction|TickThrow :E e))
  (if (== @Act 4)
    (if (and (== @ActStep 0) (> e 0.6))
      (set! ActStep 1)
      (CallFunction|SummonHelpers))
    (if (> e 1.6)
      (CallFunction|EndAct)))
  (if (== @Act 5)
    (if (> e 1.0)
      (CallFunction|EndAct)))
  (if (== @Act 6)
    (CallFunction|TickShift :E e)))"""),

    # phase shift: scream (StartAct), smash at BossShiftSmashAt: shock ring, sound, the player's screen blurs,
    # phase 3 enrages; the fight goes on at BossShiftTime
    F(WARDEN, "TickShift", """(fn TickShift (E)
  (if (and (== @ActStep 0) (>= E T.BossShiftSmashAt))
    (set! ActStep 1)
    (Animation|PlayAnimMontage :AnimMontage "$AM/AM_Slam.AM_Slam" :InPlayRate 1.3)
    (Audio|PlaySound2D :Sound "$SMASH" :VolumeMultiplier 1.0)
    (Transformation|SetRelativeScale3D :self @SlamRing :NewScale3D (Math|Vector|MakeVector 0.05 0.05 0.25))
    (Rendering|SetVisibility :self @SlamRing :bNewVisibility true)
    (CallFunction|EmitNoise :Tag "Combat" :Range T.CombatNoiseRange)
    (if (== @Phase 3)
      (CallFunction|Enrage))
    (bind p (Utilities|Casting|CastToBP_Player :Object @Target)
      (:then
        (Class|BPPlayer|Blur :self p :Seconds T.BossShiftBlurTime))
      (:CastFailed)))
  (if (== @ActStep 1)
    (bind k (Math|Float|Clamp(Float) (/ (- E T.BossShiftSmashAt) 0.35) 0.05 1.0))
    (bind s (* k (/ (* T.SlamRadius 2.0) 50.0)))
    (Transformation|SetRelativeScale3D :self @SlamRing :NewScale3D (Math|Vector|MakeVector s s 0.25))
    (if (>= E (+ T.BossShiftSmashAt 0.5))
      (set! ActStep 2)
      (Rendering|SetVisibility :self @SlamRing :bNewVisibility false)))
  (if (>= E T.BossShiftTime)
    (set! bPhaseShift false)
    (CallFunction|UpdateTag)
    (CallFunction|EndAct)))"""),

    F(WARDEN, "EndAct", """(fn EndAct ()
  (set! bBusy false)
  (set! ActStep 0)
  (Rendering|SetVisibility :self @SlamRing :bNewVisibility false)
  (Rendering|SetVisibility :self @ChargeLane :bNewVisibility false)
  (CallFunction|RestoreMove)
  (if @bAwake
    (AI|SetFocus :self @Ctrl :NewFocus @Target)))"""),

    F(WARDEN, "AbortAct", """(fn AbortAct ()
  (if @bStunned
    (set! bStunned false)
    (set! BodyColor (select @bEnraged @RageColor @BaseColor))
    (CallFunction|ApplyTint))
  (Animation|StopAnimMontage)
  (AI|Navigation|StopMovement :self @Ctrl)
  (CallFunction|EndAct))"""),

    F(WARDEN, "FaceTarget", """(fn FaceTarget ()
  (bind to (- (Transformation|GetActorLocation :self @Target) (Transformation|GetActorLocation)))
  (bind yaw (.yaw (Math|Conversions|RotationFromXVector to)))
  (Transformation|SetActorRotation :NewRotation (Math|Rotator|MakeRotator :Roll 0.0 :Pitch 0.0 :Yaw yaw)))"""),

    F(WARDEN, "HitArea", """(fn HitArea (Radius Damage)
  (bind here (Transformation|GetActorLocation))
  (bind all (Actor|GetAllActorsOfClass :ActorClass "$CHAR_C"))
  (for a all
    (if (CallFunction|IsEnemyOf :Other a)
      (bind there (Transformation|GetActorLocation :self a))
      (if (and (< (Math|Vector|Distance2D(Vector) here there) (+ Radius 40.0))
               (< (Math|Float|Absolute(Float) (- (.z there) (.z here))) 300.0))
        (Game|Damage|ApplyDamage :DamagedActor a :BaseDamage Damage :EventInstigator @Ctrl :DamageCauser self)))))"""),

    # Slam: the red disc grows to the hit radius during the telegraph, the hit lands when it is full
    F(WARDEN, "TickSlam", """(fn TickSlam (E)
  (if (== @ActStep 0)
    (bind k (Math|Float|Clamp(Float) (/ E T.SlamTelegraph) 0.05 1.0))
    (bind s (* k (/ T.SlamRadius 50.0)))
    (Transformation|SetRelativeScale3D :self @SlamRing :NewScale3D (Math|Vector|MakeVector s s 0.25))
    (if (>= E T.SlamTelegraph)
      (set! ActStep 1)
      (Rendering|SetVisibility :self @SlamRing :bNewVisibility false)
      (Animation|PlayAnimMontage :AnimMontage "$AM/AM_Slam.AM_Slam" :InPlayRate 1.3)
      (CallFunction|HitArea :Radius T.SlamRadius :Damage T.SlamDamage)
      (CallFunction|EmitNoise :Tag "Combat" :Range T.CombatNoiseRange)))
  (if (> E (+ T.SlamTelegraph 0.8))
    (CallFunction|EndAct)))"""),

    # Charge: the direction is locked when the telegraph starts (the lane shows it), so a sidestep dodges it
    F(WARDEN, "AimCharge", """(fn AimCharge ()
  (AI|ClearFocus :self @Ctrl)
  (bind here (Transformation|GetActorLocation))
  (bind to (- (Transformation|GetActorLocation :self @Target) here))
  (bind flat (Math|Vector|Normalize (Math|Vector|MakeVector (.x to) (.y to) 0.0)))
  (set! ChargeDir flat)
  (Transformation|SetActorRotation :NewRotation (Math|Conversions|RotationFromXVector flat))
  (bind len (Math|Float|Clamp(Float) (+ (Math|Vector|VectorLength to) 300.0) 600.0 (* T.ChargeSpeed T.ChargeMaxTime)))
  (Transformation|SetRelativeLocation :self @ChargeLane :NewLocation (Math|Vector|MakeVector (/ len 2.0) 0.0 $FEETZ))
  (Transformation|SetRelativeScale3D :self @ChargeLane :NewScale3D (Math|Vector|MakeVector (/ len 100.0) 2.0 0.25))
  (Rendering|SetVisibility :self @ChargeLane :bNewVisibility true))"""),

    F(WARDEN, "TickCharge", """(fn TickCharge (E)
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (if (== @ActStep 0)
    (if (>= E T.ChargeTelegraph)
      (CallFunction|BeginRun))
    (return))
  (if (== @ActStep 1)
    (CallFunction|ChargeStep)
    (return))
  (if (== @ActStep 3)
    (if (>= now @StunUntil)
      (CallFunction|EndStun))
    (return))
  (if (> (- now @StepAt) 0.6)
    (CallFunction|EndAct)))"""),

    F(WARDEN, "BeginRun", """(fn BeginRun ()
  (set! ActStep 1)
  (set! ChargeStart (Utilities|Time|GetGameTimeinSeconds))
  (Rendering|SetVisibility :self @ChargeLane :bNewVisibility false)
  (Animation|StopAnimMontage)
  (bind sp (* T.ChargeSpeed (select @bEnraged T.EnrageSpeedMultiplier 1.0)))
  (Class|CharacterMovementComponent|SetMaxWalkSpeed :self @Character:CharacterMovement :MaxWalkSpeed sp)
  (Class|CharacterMovementComponent|SetMaxAcceleration :self @Character:CharacterMovement :MaxAcceleration 8000.0)
  (CallFunction|EmitNoise :Tag "Combat" :Range T.CombatNoiseRange))"""),

    # player first (20 dmg + knock back), then a wall ahead (ArenaWall tag = stunned), then time / blocked
    F(WARDEN, "ChargeStep", """(fn ChargeStep ()
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (bind here (Transformation|GetActorLocation))
  (bind tl (Transformation|GetActorLocation :self @Target))
  (if (and (not @bChargeHit) (< (Math|Vector|Distance(Vector) here tl) 210.0))
    (set! bChargeHit true)
    (Game|Damage|ApplyDamage :DamagedActor @Target :BaseDamage T.ChargeDamage :EventInstigator @Ctrl :DamageCauser self)
    (Character|LaunchCharacter :self @Target :LaunchVelocity (+ (* @ChargeDir 900.0) (Math|Vector|MakeVector 0.0 0.0 350.0)) :bXYOverride true :bZOverride true)
    (CallFunction|EndCharge)
    (return))
  (bind (hit ok) (Collision|LineTraceByChannel :Start here :End (+ here (* @ChargeDir 170.0)) :TraceChannel "TraceTypeQuery1"))
  (if ok
    (bind (bb io tm ds lo ip nm inn pm actor hcomp hbn bn hitem ei fi tst ten) (Collision|BreakHitResult hit))
    (if (Actor|ActorHasTag :self actor :Tag "ArenaWall")
      (CallFunction|Stun)
      (return))
    (CallFunction|EndCharge)
    (return))
  (bind run (- now @ChargeStart))
  (bind spd (Math|Vector|VectorLength (Transformation|GetVelocity)))
  (if (or (> run T.ChargeMaxTime) (and (> run 0.4) (< spd 250.0)))
    (CallFunction|EndCharge)
    (return))
  (Pawn|Input|AddMovementInput :WorldDirection @ChargeDir :ScaleValue 1.0))"""),

    F(WARDEN, "EndCharge", """(fn EndCharge ()
  (Components|Movement|StopMovementImmediately :self @Character:CharacterMovement)
  (CallFunction|RestoreMove)
  (set! ActStep 2)
  (set! StepAt (Utilities|Time|GetGameTimeinSeconds)))"""),

    F(WARDEN, "Stun", """(fn Stun ()
  (Components|Movement|StopMovementImmediately :self @Character:CharacterMovement)
  (CallFunction|RestoreMove)
  (set! bStunned true)
  (set! StunUntil (+ (Utilities|Time|GetGameTimeinSeconds) T.StunTime))
  (set! ActStep 3)
  (set! BodyColor @StunColor)
  (CallFunction|ApplyTint)
  (Animation|PlayAnimMontage :AnimMontage "$AM/AM_Hammer.AM_Hammer" :InPlayRate 0.6)
  (CallFunction|Say :EventName "Bark.Boss.Stunned" :Cooldown 0.0)
  (CallFunction|EmitNoise :Tag "Combat" :Range T.CombatNoiseRange)
  (CallFunction|UpdateTag))"""),

    F(WARDEN, "EndStun", """(fn EndStun ()
  (set! bStunned false)
  (Animation|StopAnimMontage)
  (set! BodyColor (select @bEnraged @RageColor @BaseColor))
  (CallFunction|ApplyTint)
  (CallFunction|UpdateTag)
  (set! ActStep 2)
  (set! StepAt (Utilities|Time|GetGameTimeinSeconds)))"""),

    F(WARDEN, "TickThrow", """(fn TickThrow (E)
  (if (and (== @ActStep 0) (>= E 0.6))
    (set! ActStep 1)
    (CallFunction|ThrowRock))
  (if (> E 1.3)
    (CallFunction|EndAct)))"""),

    # lobbed boulder = BP_Projectile kind 3 with gravity; aims a little ahead of a moving target
    F(WARDEN, "ThrowRock", """(fn ThrowRock ()
  (bind here (Transformation|GetActorLocation))
  (bind fwd (Transformation|GetActorForwardVector))
  (bind start (+ here (+ (* fwd 90.0) (Math|Vector|MakeVector 0.0 0.0 110.0))))
  (bind tl (Transformation|GetActorLocation :self @Target))
  (bind aim (+ tl (* (Transformation|GetVelocity :self @Target) 0.5)))
  (bind (v ok) (Game|SuggestProjectileVelocityCustomArc :StartPos start :EndPos (- aim (Math|Vector|MakeVector 0.0 0.0 60.0)) :OverrideGravityZ 0.0 :ArcParam 0.6))
  (if (not ok)
    (return))
  (Animation|PlayAnimMontage :AnimMontage "$AM/AM_Lunge.AM_Lunge" :InPlayRate 1.2)
  (bind spawned (Game|SpawnActorfromClass :Class "$PROJ_C"
     :SpawnTransform (Math|Transform|MakeTransform :Location start :Rotation (Math|Conversions|RotationFromXVector v))
     :CollisionHandlingOverride "AlwaysSpawn" :Owner self))
  (bind pr (Utilities|Casting|CastToBP_Projectile :Object spawned)
    (:then
      (Class|BPProjectile|Launch :self pr :Dmg T.ThrowDamage :TeamIn 1 :KindIn 3 :SpeedIn (Math|Vector|VectorLength v) :GravityIn 1.0))
    (:CastFailed)))"""),

    F(WARDEN, "SummonHelpers", """(fn SummonHelpers ()
  (bind n (Utilities|Array|Length @SummonSpots))
  (if (< n 1)
    (return))
  (bind face (Transformation|GetActorRotation))
  (bind a (Game|SpawnActorfromClass :Class "$BANDIT_C"
     :SpawnTransform (Math|Transform|MakeTransform :Location (Utilities|Array|Get(acopy) @SummonSpots 0) :Rotation face)
     :CollisionHandlingOverride "AdjustIfPossibleButAlwaysSpawn"))
  (CallFunction|Enlist :Who a)
  (if (or (< n 2) (< T.SummonCount 2))
    (return))
  (bind b (Game|SpawnActorfromClass :Class "$ARCHER_C"
     :SpawnTransform (Math|Transform|MakeTransform :Location (Utilities|Array|Get(acopy) @SummonSpots 1) :Rotation face)
     :CollisionHandlingOverride "AdjustIfPossibleButAlwaysSpawn"))
  (CallFunction|Enlist :Who b))"""),

    # a spawned bandit is possessed before SpawnActor returns, so its AIC can be told about the player now
    F(WARDEN, "Enlist", """(fn Enlist (Who)
  (Utilities|Array|Add @Summoned Who)
  (bind ch (Utilities|Casting|CastToBP_HMCharacter :Object Who)
    (:then
      (bind c (Utilities|Casting|CastToAIC_Bandit :Object (Pawn|GetController :self ch))
        (:then
          (Class|AICBandit|HandleHit :self c :Who @Target))
        (:CastFailed)))
    (:CastFailed)))"""),

    F(WARDEN, "Enrage", """(fn Enrage ()
  (if @bEnraged
    (return))
  (set! bEnraged true)
  (set! WalkSpeed (* T.BossWalkSpeed T.EnrageSpeedMultiplier))
  (set! RunSpeed @WalkSpeed)
  (if (not (and (== @Act 2) (== @ActStep 1)))
    (CallFunction|SetRunning :Run false))
  (if (not @bStunned)
    (set! BodyColor @RageColor)
    (CallFunction|ApplyTint))
  (CallFunction|Say :EventName "Bark.Boss.Enrage" :Cooldown 0.0)
  (CallFunction|UpdateTag))"""),
    CMP(WARDEN),
]


# ----------------------------------------------------------------------------- AIC_Warden
def aic_glue():
    """OnTargetPerceptionUpdated (component bound event) -> HandlePerception, wired by hand (as in 09/12)."""
    bp, g = AIC, "EventGraph"
    ev = BS.create_component_bound_event(bp, g, "Perception", "OnTargetPerceptionUpdated", 0.0, 400.0)
    call = BS.create_node_by_key(bp, g, "FUNC AIC_Warden_C::HandlePerception", 420.0, 400.0)
    if not ev or not call:
        print("  !! glue node failed", ev, call)
        return
    for a, b in (("then", "execute"), ("Actor", "Actor"), ("Stimulus", "Stimulus")):
        if not BS.connect_nodes(bp, g, ev, a, call, b):
            print("  !! connect", a, "->", b)
    print("perception glue ok")


def _template(bp, cls):
    b = hmlib.load(bp)
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    for h in sds.k2_gather_subobject_data_for_blueprint(b):
        d = unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h)
        o = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(d)
        if isinstance(o, cls):
            return b, o
    return b, None


def tune(n):
    return float(unreal.load_asset(DA).get_editor_property(n))


def perception_config():
    """Sight: the dormant Warden turns to watch the player walk up to the arena (HandlePerception)."""
    b, comp = _template(AIC, unreal.AIPerceptionComponent)
    if comp is None:
        print("  !! no perception template")
        return
    aff = unreal.AISenseAffiliationFilter()
    for f in ("detect_enemies", "detect_neutrals", "detect_friendlies"):
        aff.set_editor_property(f, True)
    sight = unreal.new_object(unreal.AISenseConfig_Sight, comp)
    sight.set_editor_property("sight_radius", tune("BossSightRadius"))
    sight.set_editor_property("lose_sight_radius", tune("BossLoseSightRadius"))
    sight.set_editor_property("peripheral_vision_angle_degrees", tune("BossHalfAngle"))
    sight.set_editor_property("detection_by_affiliation", aff)
    sight.set_editor_property("max_age", 2.0)
    comp.modify()
    comp.set_editor_property("senses_config", [sight])
    comp.set_editor_property("dominant_sense", unreal.AISense_Sight.static_class())
    unreal.BlueprintEditorLibrary.compile_blueprint(b)
    hmlib.save(AIC)
    print("perception senses:", [type(s).__name__ for s in comp.get_editor_property("senses_config")])


def brain_ref():
    """Brain component template: ST_Warden, started by StartBrain (0.3 s after possession), not on BeginPlay."""
    b, comp = _template(AIC, unreal.StateTreeAIComponent)
    if comp is None:
        print("  !! no StateTreeAIComponent template")
        return
    ref = unreal.StateTreeReference()
    ref.set_editor_property("state_tree", hmlib.load(ST))
    comp.modify()
    comp.set_editor_property("state_tree_ref", ref)
    comp.set_editor_property("start_logic_automatically", False)
    unreal.BlueprintEditorLibrary.compile_blueprint(b)
    hmlib.save(AIC)
    print("Brain tree:", comp.get_editor_property("state_tree_ref").get_editor_property("state_tree"),
          "auto start:", comp.get_editor_property("start_logic_automatically"))


AIC_JOBS = [
    EG(AIC, """(event EventOnPossess (PossessedPawn)
  (CallFunction|SetupBrain :P PossessedPawn))"""),
    aic_glue,
    perception_config,

    F(AIC, "SetupBrain", """(fn SetupBrain (P)
  (bind w (Utilities|Casting|CastToBP_Warden :Object P)
    (:then
      (set! Warden w)
      (Utilities|Time|SetTimerbyFunctionName :Object self :FunctionName "StartBrain" :Time 0.3 :bLooping false))
    (:CastFailed)))"""),

    F(AIC, "StartBrain", """(fn StartBrain ()
  ($STARTLOGIC :self @Brain))"""),

    F(AIC, "StopBrain", """(fn StopBrain ()
  ($STOPLOGIC :self @Brain :Reason "Dead"))"""),

    F(AIC, "HandlePerception", """(fn HandlePerception (Actor Stimulus)
  (if (Class|BPWarden|GetbAwake :self @Warden)
    (return))
  (if (!= Actor (Game|GetPlayerPawn :PlayerIndex 0))
    (return))
  (bind (age expAge strength loc recv tag sensed) (Utilities|Struct|BreakAIStimulus Stimulus))
  (if sensed
    (AI|SetFocus :NewFocus Actor)
    (else
      (AI|ClearFocus))))"""),
    CMP(AIC),
]


# ----------------------------------------------------------------------------- StateTree tasks
TASK_JOBS = [
    EG(BRAIN, """(event AddEvent|EventTick (DeltaTime)
  (CallFunction|Think))"""),

    # the brain: distance to the target + one ready flag per attack (cooldown + phase gate), written onto the
    # Warden where the Fight children's considerations read them
    F(BRAIN, "Think", """(fn Think ()
  (bind w @Context:Warden)
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (bind ph (Class|BPWarden|GetPhase :self w))
  (bind slam (select (>= now (Class|BPWarden|GetNextSlam :self w)) 1.0 0.0))
  (bind charge (select (>= now (Class|BPWarden|GetNextCharge :self w)) 1.0 0.0))
  (bind throw (select (and (>= ph 2) (>= now (Class|BPWarden|GetNextThrow :self w))) 1.0 0.0))
  (bind summon (select (and (== ph 3) (not (Class|BPWarden|GetbSummoned :self w))) 1.0 0.0))
  (bind ok (Class|BPWarden|HasTarget :self w))
  (bind awake (Class|BPWarden|GetbAwake :self w))
  (if (and ok awake)
    (bind t (Class|BPWarden|GetTarget :self w))
    (bind d (/ (Math|Vector|Distance2D(Vector) (Transformation|GetActorLocation :self w) (Transformation|GetActorLocation :self t)) 100.0))
    (Class|BPWarden|SetBrain :self w :Dist d :Slam slam :Charge charge :Throw throw :Summon summon)
    (else
      (Class|BPWarden|SetBrain :self w :Dist 99.0 :Slam 0.0 :Charge 0.0 :Throw 0.0 :Summon 0.0))))"""),
    CMP(BRAIN),

    EG(ACT, """(event AddEvent|EventEnterState (Transition)
  (Class|BPWarden|StartAct :self @Context:Warden :A @Parameter:Act))

(event AddEvent|EventTick (DeltaTime)
  (if (not (Class|BPWarden|GetbBusy :self @Context:Warden))
    (StateTree|FinishTask :bSucceeded true)))

(event AddEvent|EventExitState (Transition)
  (if (Class|BPWarden|GetbBusy :self @Context:Warden)
    (Class|BPWarden|AbortAct :self @Context:Warden)))"""),
    CMP(ACT),
]


# ----------------------------------------------------------------------------- ST_Warden
FI, CONST = "StateTreeFloatInputConsideration", "StateTreeConstantConsideration"
CBOOL, CINT = "StateTreeCompareBoolCondition", "StateTreeCompareIntCondition"
UP = ((0.0, 0.0), (1.0, 1.0))
DOWN = ((0.0, 1.0), (1.0, 0.0))
# Fight children: (state, act, considerations, enter condition)
#   consideration = ("fi", property, min, max, curve keys) or ("const", value)
#   Charge peaks between 6 and 14 m: interval 3-17 m -> keys at (6-3)/14 and (14-3)/14
FIGHT = (
    ("Slam", 1, (("fi", "DistM", 4.0, 8.0, DOWN), ("fi", "SlamReady", 0.0, 1.0, UP)), None),
    ("Charge", 2, (("fi", "DistM", 3.0, 17.0, ((0.0, 0.0), (3.0 / 14.0, 1.0), (11.0 / 14.0, 1.0), (1.0, 0.0))),
                   ("fi", "ChargeReady", 0.0, 1.0, UP)), None),
    ("Throw", 3, (("fi", "DistM", 8.0, 15.0, UP), ("fi", "ThrowReady", 0.0, 1.0, UP)), ("GreaterOrEqual", 2)),
    ("Summon", 4, (("const", 1.0), ("fi", "SummonReady", 0.0, 1.0, UP)), ("Equal", 3)),
    ("Approach", 0, (("const", 0.15),), None),
    ("PhaseShift", 6, (("const", 1.0),), None),
)
SHIFT = "Root/Fight/PhaseShift"


def _ok(label, r):
    if not r:
        print("  !! ST", label)
    return r


def _keys(keys):
    return "(" + ",".join("(Time=%.4f,Value=%.4f)" % k for k in keys) + ")"


def _act_task(state, act):
    _ok("task " + state, STS.add_task(ST, state, "STT_WardenAct"))
    _ok("act " + state, STS.set_task_property_value(ST, state, "STT_WardenAct", "Act", str(act)))
    _ok("bind task " + state, STS.bind_task_property_to_context(ST, state, "STT_WardenAct", "Warden", "Actor"))


def _awake_condition(state, awake):
    _ok("cond " + state, STS.add_enter_condition(ST, state, CBOOL))
    _ok("cond bind " + state, STS.bind_enter_condition_property_to_context(ST, state, CBOOL, "bLeft", "Actor", "bAwake"))
    _ok("cond value " + state, STS.set_enter_condition_property_value(ST, state, CBOOL, "bRight", "True" if awake else "False"))


def st_skeleton():
    if exists(ST):
        unreal.EditorAssetLibrary.delete_asset(ST)
    _ok("create", STS.create_state_tree(ST, "StateTreeAIComponentSchema"))
    _ok("context", STS.set_context_actor_class(ST, WARDEN_C))
    _ok("Root", STS.add_state(ST, "", "Root"))
    for s in ("Dormant", "Fight"):
        _ok(s, STS.add_state(ST, "Root", s))
    _ok("utility", STS.set_selection_behavior(ST, "Root/Fight", "TrySelectChildrenWithHighestUtility"))
    for s, _a, _c, _e in FIGHT:
        _ok(s, STS.add_state(ST, "Root/Fight", s))
    _ok("brain", STS.add_global_task(ST, "STT_WardenBrain"))
    _ok("brain bind", STS.bind_global_task_property_to_context(ST, "STT_WardenBrain", "Warden", "Actor"))
    STS.set_state_description(ST, "Root/Dormant", "Asleep in the arena: walk home and wait for BP_BossArena to wake the Warden.")
    STS.set_state_description(ST, "Root/Fight", "Awake: every time an act ends, the child with the highest utility runs next.")
    STS.save_state_tree(ST)
    print("ST skeleton ok")


def st_dormant_fight():
    _act_task("Root/Dormant", 5)
    _awake_condition("Root/Dormant", False)
    _ok("dormant trans", STS.add_transition(ST, "Root/Dormant", "OnStateCompleted", "GotoState", "Root"))
    _awake_condition("Root/Fight", True)
    _ok("fight trans", STS.add_transition(ST, "Root/Fight", "OnTick", "GotoState", "Root", "High"))
    _ok("fight trans cond", STS.add_transition_condition(ST, "Root/Fight", 0, CBOOL))
    _ok("fight trans bind", STS.bind_transition_condition_property_to_context(ST, "Root/Fight", 0, CBOOL, "bLeft",
                                                                              "Actor", "bAwake"))
    _ok("fight trans value", STS.set_transition_condition_property_value(ST, "Root/Fight", 0, CBOOL, "bRight", "False"))
    STS.save_state_tree(ST)
    print("ST dormant/fight ok")


def st_children():
    for name, act, cons, cond in FIGHT:
        s = "Root/Fight/" + name
        _act_task(s, act)
        for c in cons:
            if c[0] == "const":
                _ok("const " + name, STS.add_consideration(ST, s, "Constant"))
                _ok("const value " + name, STS.set_consideration_property_value(ST, s, CONST, "Constant", "%.3f" % c[1]))
                continue
            _k, prop, lo, hi, keys = c
            _ok("fi " + name, STS.add_consideration(ST, s, "FloatInput"))
            _ok("fi bind " + name, STS.bind_consideration_property_to_context(ST, s, FI, "Input", "Actor", prop))
            _ok("fi interval " + name, STS.set_consideration_property_value(ST, s, FI, "Interval",
                                                                           "(Min=%.2f,Max=%.2f)" % (lo, hi)))
            _ok("fi curve " + name, STS.set_consideration_property_value(
                ST, s, FI, "ResponseCurve.CurveInfo.EditorCurveData.Keys", _keys(keys)))
        # every act needs bPhaseShift false, PhaseShift needs it true; from any act a tick transition
        # jumps to PhaseShift as soon as the flag is set
        _ok("shift cond " + name, STS.add_enter_condition(ST, s, CBOOL))
        _ok("shift bind " + name, STS.bind_enter_condition_property_to_context(ST, s, CBOOL, "bLeft", "Actor", "bPhaseShift"))
        _ok("shift value " + name, STS.set_enter_condition_property_value(ST, s, CBOOL, "bRight",
                                                                          "True" if s == SHIFT else "False"))
        if cond:
            op, val = cond
            _ok("phase cond " + name, STS.add_enter_condition(ST, s, CINT))
            _ok("phase bind " + name, STS.bind_enter_condition_property_to_context(ST, s, CINT, "Left", "Actor", "Phase"))
            _ok("phase op " + name, STS.set_enter_condition_property_value(ST, s, CINT, "Operator", op))
            _ok("phase value " + name, STS.set_enter_condition_property_value(ST, s, CINT, "Right", str(val)))
        _ok("trans " + name, STS.add_transition(ST, s, "OnStateCompleted", "GotoState", "Root/Fight"))
        if s != SHIFT:
            _ok("to shift " + name, STS.add_transition(ST, s, "OnTick", "GotoState", SHIFT, "High"))
            _ok("to shift cond " + name, STS.add_transition_condition(ST, s, 1, CBOOL))
            _ok("to shift bind " + name, STS.bind_transition_condition_property_to_context(ST, s, 1, CBOOL, "bLeft",
                                                                                            "Actor", "bPhaseShift"))
            _ok("to shift value " + name, STS.set_transition_condition_property_value(ST, s, 1, CBOOL, "bRight", "True"))
    STS.save_state_tree(ST)
    print("ST children ok")


def st_compile():
    r = STS.compile_state_tree(ST)
    print("ST compile:", r.success)
    for e in r.errors:
        print("  ERR", e)
    for w in r.warnings:
        print("  WARN", w)
    STS.save_state_tree(ST)
    info = STS.get_state_tree_info(ST)
    for s in info.all_states:
        d = s.to_dict()
        print("  %-22s %-38s tasks=%d cons=%d conds=%d trans=%d" % (
            d["path"], d["selection_behavior"], len(d["tasks"]), len(d.get("considerations", [])),
            len(d["enter_conditions"]), len(d["transitions"])))


ST_JOBS = [st_skeleton, st_dormant_fight, st_children, st_compile, brain_ref]


# ----------------------------------------------------------------------------- BP_BossArena
def arena_defaults():
    bp = ARENA
    hmlib.cprop(bp, "Gate", "StaticMesh", "/Engine/BasicShapes/Cube.Cube")
    hmlib.cprop(bp, "Gate", "OverrideMaterials", "({}/MI_Metal.MI_Metal)".format(MAT))
    hmlib.cprop(bp, "Gate", "RelativeLocation", "(X=0.0,Y=0.0,Z=200.0)")
    hmlib.cprop(bp, "Gate", "RelativeScale3D", "(X=1.2,Y=10.8,Z=6.0)")   # one wall segment (05_world_place)
    hmlib.collision(bp, "Gate", "NoCollision")
    hmlib.cprop(bp, "Gate", "bVisible", "False")
    hmlib.set_cdo(bp, "Tags", '("ArenaWall","Wall")')   # a charge into the closed gate stuns too
    hmlib.compile_bp(bp, quiet=True)


ARENA_JOBS = [
    arena_defaults,
    EG(ARENA, """(event EventBeginPlay
  (CallFunction|SetGate :Closed false)
  (Utilities|Time|SetTimerbyFunctionName :Object self :FunctionName "Check" :Time 0.2 :bLooping true))"""),

    F(ARENA, "SetGate", """(fn SetGate (Closed)
  (Rendering|SetVisibility :self @Gate :bNewVisibility Closed)
  (if Closed
    (Collision|SetCollisionProfileName :self @Gate :InCollisionProfileName "BlockAll")
    (else
      (Collision|SetCollisionProfileName :self @Gate :InCollisionProfileName "NoCollision"))))"""),

    F(ARENA, "HasWarden", """(fn HasWarden ()
  (Utilities|IsValid @Warden
    (:"Is Valid"
      (return true))
    (:"Is Not Valid"
      (return false))))"""),

    F(ARENA, "Check", """(fn Check ()
  (if @bDone
    (return))
  (bind p (Utilities|Casting|CastToBP_Player :Object (Game|GetPlayerPawn :PlayerIndex 0))
    (:then
      (CallFunction|CheckPlayer :P p))
    (:CastFailed)))"""),

    # enter (26 m from the centre, the walls stand at 30 m) -> fight; dead or respawned outside -> reset
    F(ARENA, "CheckPlayer", """(fn CheckPlayer (P)
  (bind has (CallFunction|HasWarden))
  (if (not has)
    (return))
  (bind walive (Class|BPHMCharacter|IsAlive :self @Warden))
  (if (not walive)
    (CallFunction|Finish :P P)
    (return))
  (bind pl (Transformation|GetActorLocation :self P))
  (bind d (Math|Vector|Distance2D(Vector) pl @Center))
  (bind palive (Class|BPHMCharacter|IsAlive :self P))
  (if @bFightOn
    (if (or (not palive) (> d 3200.0))
      (CallFunction|ResetFight :P P))
    (else
      (if (and palive (and (< d 2600.0) (< (Math|Float|Absolute(Float) (- (.z pl) (.z @Center))) 800.0)))
        (CallFunction|StartFight :P P)))))"""),

    F(ARENA, "StartFight", """(fn StartFight (P)
  (set! bFightOn true)
  (CallFunction|SetGate :Closed true)
  (Class|BPWarden|Wake :self @Warden :Who P)
  (Class|WBPHUD|SetBoss :self (Class|BPPlayer|GetHUD :self P) :B @Warden)
  (Class|BPPlayer|Toast :self P :Msg "The gate slams shut behind you." :Seconds 2.5))"""),

    F(ARENA, "ResetFight", """(fn ResetFight (P)
  (set! bFightOn false)
  (CallFunction|SetGate :Closed false)
  (Class|BPWarden|ResetBoss :self @Warden)
  (Class|WBPHUD|SetBoss :self (Class|BPPlayer|GetHUD :self P)))"""),

    F(ARENA, "Finish", """(fn Finish (P)
  (set! bDone true)
  (set! bFightOn false)
  (CallFunction|SetGate :Closed false)
  (Class|BPPlayer|AddGold :self P :Amount T.BossRewardGold)
  (bind msg (Utilities|String|Append (Utilities|String|Append "The Warden has fallen!  +" (Utilities|String|ToString(Integer) T.BossRewardGold)) " gold.  Mira may have something new..."))
  (Class|BPPlayer|Toast :self P :Msg (Utilities|Text|ToText(String) msg) :Seconds 5.0)
  (bind shop (Utilities|Casting|CastToBP_Shop :Object (Actor|GetActorOfClass :ActorClass "$SHOP_C"))
    (:then
      (Class|BPShop|UnlockLocked :self shop))
    (:CastFailed)))"""),
    CMP(ARENA),
]


# ----------------------------------------------------------------------------- placement
def place():
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if a.get_actor_label() in ("Warden", "BossArena"):
            eas.destroy_actor(a)
    spots = {a.get_actor_label(): a for a in eas.get_all_level_actors()
             if a.get_actor_label().startswith("Spot_Arena")}
    hx, hy = hm_world.HILL[0], hm_world.HILL[1]
    cz = hm_world.height(hx, hy) * 100.0
    w = eas.spawn_actor_from_class(hmlib.resolve_class(WARDEN_C), unreal.Vector(hx * 100.0, hy * 100.0, cz + CAP_HH + 5.0),
                                   unreal.Rotator(roll=0.0, pitch=0.0, yaw=150.0))
    w.set_actor_label("Warden")
    w.set_folder_path("AI/Warden")
    summon = [spots[n].get_actor_location() for n in ("Spot_ArenaSummon_1", "Spot_ArenaSummon_2") if n in spots]
    w.set_editor_property("SummonSpots", summon)
    gx = hx + 30.0 * math.cos(math.radians(150.0))
    gy = hy + 30.0 * math.sin(math.radians(150.0))
    gz = hm_world.height(gx, gy) * 100.0
    ar = eas.spawn_actor_from_class(hmlib.resolve_class(ARENA_C), unreal.Vector(gx * 100.0, gy * 100.0, gz),
                                    unreal.Rotator(roll=0.0, pitch=0.0, yaw=150.0))
    ar.set_actor_label("BossArena")
    ar.set_folder_path("World/Ruins")
    ar.set_editor_property("Warden", w)
    ar.set_editor_property("Center", unreal.Vector(hx * 100.0, hy * 100.0, cz + 90.0))
    print("Warden at", w.get_actor_location(), "summon spots", len(summon), "| arena gate at", ar.get_actor_location())
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()


STEPS = {
    "assets": [make_assets],
    "sounds": [import_sounds],
    "sigs": [sig_warden, sig_aic, sig_tasks, sig_arena],
    "warden": WARDEN_JOBS,
    "aic": AIC_JOBS,
    "tasks": TASK_JOBS,
    "st": ST_JOBS,
    "arena": ARENA_JOBS,
    "place": [place],
}

hmlib.run_steps(STEPS, list(globals().get("HM_STEPS") or []))
