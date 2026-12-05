"""Layer 8 - Rook, the companion.
BP_Rook (team 0, never dies, regenerates), AIC_Rook (sight perception, command, target, follow spot with
hysteresis, sprint, teleport behind the camera, heal, step aside, barks), BB_Rook, BT_Rook,
BTS_RookBrain (custom service that runs AIC_Rook.Think), EQS_FollowSpot + EQS_RookCombatSpot with the new
contexts EQC_Camera and EQC_NoStand, BP_Player.LinkRook, placement next to the PlayerStart.
Reused from the bandit layer: BTT_ShootArrow (UseRookDamage, MissFirst off), BTS_FocusTarget, EQC_Player,
EQC_Target (reads the querier's TargetActor key, so it works with BB_Rook too).

Steps (resumable driver): assets bb sigs ctx pawn aic nodes eqs bt place
Every step is a list of small jobs so one editor call stays inside the 30 s Python limit. Idempotent.
Run with PIE stopped.

Commands (E_RookCommand / player keys 1 2 3): 0 Follow, 1 Stay, 2 Attack my target.
"""
import importlib
import json
import sys

AGENT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)
import unreal  # noqa: E402
import hmlib  # noqa: E402
import dsl  # noqa: E402
import hm_world  # noqa: E402
import aibuild as ab  # noqa: E402
for _m in (hmlib, dsl, hm_world, ab):
    importlib.reload(_m)

BS = unreal.BlueprintService
EQS = unreal.EnvQueryService
N = ab.N
CH = "/Game/Hollowmere/Characters"
CORE = "/Game/Hollowmere/Core"
DATA = "/Game/Hollowmere/Data"
AI = "/Game/Hollowmere/AI"
SH = AI + "/Shared"
RD = AI + "/Rook"
DA = DATA + "/DA_AITuning.DA_AITuning"

BB = RD + "/BB_Rook"
BT = RD + "/BT_Rook"
AIC = RD + "/AIC_Rook"
BASE = CH + "/BP_HMCharacter"
ROOK = CH + "/BP_Rook"
PLAYER = CH + "/BP_Player"
TOD = CORE + "/BP_TimeOfDay"
NOSTAND_C = "/Game/Hollowmere/World/BP_NoStandZone.BP_NoStandZone_C"
VILLAGE_SQ_CM = (-28000.0, 18000.0)  # VILLAGE_SQ in 05_world_place.py, in cm
VILLAGE_RADIUS = 6000.0              # cm: "entered the village" for the EnterVillage bark


def cpath(p):
    return p + "." + p.rsplit("/", 1)[-1] + "_C"


def objp(p):
    return p + "." + p.rsplit("/", 1)[-1]


CHAR_C, ROOK_C, AIC_C, TOD_C = map(cpath, (BASE, ROOK, AIC, TOD))
NODES = {"BTS_RookBrain": "/Script/AIModule.BTService_BlueprintBase"}
CONTEXTS = ("EQC_Camera", "EQC_NoStand")
STATE_TAGS = ("Follow", "Stay", "Attack", "StepAside", "Teleport")  # AI.Rook.*; 0-2 follow E_RookCommand

TOKENS = {"$TOD_C": TOD_C, "$BB": objp(BB), "$BT": objp(BT), "$NOSTAND_C": NOSTAND_C,
          "$VX": "%.1f" % VILLAGE_SQ_CM[0], "$VY": "%.1f" % VILLAGE_SQ_CM[1], "$VR": "%.1f" % VILLAGE_RADIUS}


def X(code):
    for k in sorted(TOKENS, key=len, reverse=True):
        code = code.replace(k, TOKENS[k])
    return code


def node(n):
    return RD + "/" + n


def exists(p):
    return unreal.EditorAssetLibrary.does_asset_exist(p)


# ----------------------------------------------------------------------------- small helpers (as in 09/10)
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


def OF(bp, name, code):
    """Function-graph override of an inherited event with OUT params (see 09_bandits.py)."""
    def job():
        for n in BS.get_nodes_in_graph(bp, "EventGraph", 0, "", False):
            if n.node_title == "Event " + name:
                BS.delete_node(bp, "EventGraph", n.node_id)
        if not [g for g in dsl.graphs(bp) if g.endswith(":" + name)]:
            dsl.add_function(bp, name)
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


# ----------------------------------------------------------------------------- assets + blackboard
def make_assets():
    hmlib.ensure_dirs(AI, SH, RD)
    for n, parent in NODES.items():
        hmlib.create_bp(node(n), parent)
    for n in CONTEXTS:
        hmlib.create_bp(SH + "/" + n, "/Script/AIModule.EnvQueryContext_BlueprintBase")
    hmlib.create_bp(AIC, "/Script/AIModule.AIController")
    hmlib.create_bp(ROOK, CHAR_C)


BB_KEYS = (
    ("Player", "Object", "The player pawn (set by AIC_Rook once the pawn exists)"),
    ("Command", "Enum", "E_RookCommand - Follow / Stay / Attack, set by the player's keys 1 2 3"),
    ("FollowLocation", "Vector", "Current follow spot; kept while still valid (hysteresis in AIC_Rook.UpdateFollowSpot)"),
    ("FollowCandidate", "Vector", "Newest EQS_FollowSpot winner (BTService_RunEQS every RookFollowRequery s)"),
    ("StayLocation", "Vector", "Where Rook was told to stay"),
    ("TargetActor", "Object", "The player's current target while the command is Attack"),
    ("TargetVisible", "Bool", "Rook has line of sight to TargetActor (BTS_FocusTarget reads it)"),
    ("CombatLocation", "Vector", "EQS_RookCombatSpot winner: 3-6 m from the target, out of the player's line of fire"),
    ("StepAsideLocation", "Vector", "Side step out of the player's way"),
    ("WantsStepAside", "Bool", "Player walked into Rook - step aside (cleared after 1.5 s)"),
    ("AttackCooldown", "Float", "DA_AITuning.RookAttackCooldown"),
)


def make_bb():
    ab.make_bb(BB, BB_KEYS, {"Command": DATA + "/E_RookCommand.E_RookCommand", "Player": "/Script/Engine.Actor",
                             "TargetActor": "/Script/Engine.Actor"})


def ensure_bt():
    """The tree must exist before SetupBrain names it (a RunBehaviorTree pin naming a missing asset is saved
    empty - debug.md)."""
    if not exists(BT):
        print("BT created:", ab.BTS.create_behavior_tree(BT, BB) or "ok")


# ----------------------------------------------------------------------------- signatures
AIC_FUNCS = (("SetupBrain", (("P", "Pawn"),), ()),
             ("SetCommand", (("Cmd", "int"), ("Bark", "bool")), ()),
             ("Think", (), ()),
             ("FindPlayer", (), (("Ok", "bool"),)),
             ("UpdateTarget", (), ()),
             ("DropTarget", (("Killed", "bool"),), ()),
             ("UpdateFollowSpot", (), ()),
             ("UpdateMovement", (), ()),
             ("TryTeleport", (), ()),
             ("UpdateSupport", (), ()),
             ("UpdateBarks", (), ()),
             ("UpdateStateTag", (), ()),
             ("HandlePerception", (("Actor", "Actor"), ("Stimulus", "FAIStimulus")), ()))


def sig_pawn():
    hmlib.func(PLAYER, "LinkRook", [("R", "BP_HMCharacter_C")], strict=True)
    hmlib.compile_bp(PLAYER, quiet=True)
    hmlib.compile_bp(ROOK, quiet=True)


def sig_aic():
    # CurCmd, not "Command": a variable called Command would give its setter the node id of SetCommand
    for n, t, d in (("Tuning", "PDA_AITuning_C", DA), ("Rook", "BP_Rook_C", ""), ("PlayerRef", "BP_Player_C", ""),
                    ("BBC", "BlackboardComponent", ""), ("TOD", "BP_TimeOfDay_C", ""), ("CurCmd", "int", "0"),
                    ("NextHeal", "float", "0.0"), ("StepUntil", "float", "-100.0"), ("bStepping", "bool", "false"),
                    ("bWasRunning", "bool", "false"), ("bInVillage", "bool", "false"), ("bWasNight", "bool", "false"),
                    ("ShownState", "int", "-1")):
        hmlib.var(AIC, n, t, d)
    hmlib.var(AIC, "StateTags", "FGameplayTag", array=True)
    hmlib.var(AIC, "CmdBarks", "name", array=True)
    hmlib.comp(AIC, "AIPerceptionComponent", "Perception")
    for f, ins, outs in AIC_FUNCS:
        hmlib.func(AIC, f, ins, outs, strict=True)
    hmlib.compile_bp(AIC, quiet=True)


def sig_nodes():
    for n in NODES:
        hmlib.var(node(n), "Tuning", "PDA_AITuning_C", DA)
        hmlib.compile_bp(node(n), quiet=True)


# ----------------------------------------------------------------------------- EQS contexts
CTX_JOBS = [
    OF(SH + "/EQC_Camera", "ProvideSingleLocation", """(fn ProvideSingleLocation (QuerierObject QuerierActor)
  (bind cam (Game|GetPlayerCameraManager :PlayerIndex 0))
  (bind loc (Camera|GetCameraLocation :self cam))
  (return loc))"""),
    OF(SH + "/EQC_NoStand", "ProvideActorsSet", """(fn ProvideActorsSet (QuerierObject QuerierActor)
  (bind all (Actor|GetAllActorsOfClass :ActorClass "$NOSTAND_C"))
  (return all))"""),
    CMP(SH + "/EQC_Camera"), CMP(SH + "/EQC_NoStand"),
]


# ----------------------------------------------------------------------------- pawn
def rook_defaults():
    bp = ROOK
    hmlib.compile_bp(bp, quiet=True)
    for k, v in (("AIControllerClass", AIC_C), ("AutoPossessAI", "PlacedInWorldOrSpawned"), ("Team", "0"),
                 ("SpeakerId", "Rook"), ("DisplayName", 'NSLOCTEXT("Hollowmere", "RookName", "Rook")'),
                 ("BodyColor", "(R=0.25,G=0.45,B=0.90,A=1.0)"), ("MaxHP", "250.0"), ("HP", "250.0")):
        hmlib.set_cdo(bp, k, v)
    hmlib.compile_bp(bp, quiet=True)
    cdo = unreal.get_default_object(unreal.load_class(None, ROOK_C))
    print("defaults Rook team", cdo.get_editor_property("Team"), "aic", cdo.get_editor_property("ai_controller_class").get_name(),
          "speaker", cdo.get_editor_property("SpeakerId"))


PAWN_JOBS = [
    rook_defaults,
    F(PLAYER, "LinkRook", """(fn LinkRook (R)
  (set! Rook R))"""),
    CMP(PLAYER),

    # the barker is set up again with Rook's global bark cooldown (BASE BeginPlay used 0)
    O(ROOK, "OnSetup", """(fn OnSetup ()
  (set! WalkSpeed T.RookWalkSpeed)
  (set! RunSpeed T.RookSprintSpeed)
  (CallFunction|SetRunning :Run false)
  (Class|BPCBarker|Setup :self @Barker :Speaker @SpeakerId :Display @DisplayName :Color @BodyColor :Cooldown T.RookBarkCooldown))"""),

    # Rook never dies: damage stops at 1 HP and he regenerates (OnTick)
    O(ROOK, "OnModifyDamage", """(fn OnModifyDamage (Damage Causer)
  (return (Math|Float|Min(Float) Damage (Math|Float|Max(Float) (- @HP 1.0) 0.0))))"""),

    O(ROOK, "OnTick", """(fn OnTick (Dt)
  (if (< @HP @MaxHP)
    (CallFunction|HealBy :Amount (* Dt 4.0))))"""),

    O(ROOK, "ReceiveCommand", """(fn ReceiveCommand (Cmd)
  (bind c (Utilities|Casting|CastToAIC_Rook :Object (Pawn|GetController))
    (:then
      (Class|AICRook|SetCommand :self c :Cmd Cmd :Bark true))
    (:CastFailed)))"""),
    CMP(ROOK),
]


# ----------------------------------------------------------------------------- controller
def aic_glue():
    """OnTargetPerceptionUpdated (component bound event) -> HandlePerception, wired by hand (see 09)."""
    bp, g = AIC, "EventGraph"
    ev = BS.create_component_bound_event(bp, g, "Perception", "OnTargetPerceptionUpdated", 0.0, 400.0)
    call = BS.create_node_by_key(bp, g, "FUNC AIC_Rook_C::HandlePerception", 420.0, 400.0)
    if not ev or not call:
        print("  !! glue node failed", ev, call)
        return
    for a, b in (("then", "execute"), ("Actor", "Actor"), ("Stimulus", "Stimulus")):
        if not BS.connect_nodes(bp, g, ev, a, call, b):
            print("  !! connect", a, "->", b)
    print("perception glue ok")


def perception_config():
    """Sight only: Rook uses it for the SeeBandits / SeeBoss barks. Fixed numbers (no Rook sight fields in
    DA_AITuning)."""
    b = hmlib.load(AIC)
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    comp = None
    for h in sds.k2_gather_subobject_data_for_blueprint(b):
        d = unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h)
        o = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(d)
        if isinstance(o, unreal.AIPerceptionComponent):
            comp = o
    if comp is None:
        print("  !! no perception template")
        return
    aff = unreal.AISenseAffiliationFilter()
    for f in ("detect_enemies", "detect_neutrals", "detect_friendlies"):
        aff.set_editor_property(f, True)
    sight = unreal.new_object(unreal.AISenseConfig_Sight, comp)
    sight.set_editor_property("sight_radius", tune("RookSightRadius"))
    sight.set_editor_property("lose_sight_radius", tune("RookLoseSightRadius"))
    sight.set_editor_property("peripheral_vision_angle_degrees", tune("RookHalfAngle"))
    sight.set_editor_property("detection_by_affiliation", aff)
    sight.set_editor_property("max_age", 3.0)
    comp.modify()
    comp.set_editor_property("senses_config", [sight])
    comp.set_editor_property("dominant_sense", unreal.AISense_Sight.static_class())
    unreal.BlueprintEditorLibrary.compile_blueprint(b)
    hmlib.save(AIC)
    print("perception senses:", [type(s).__name__ for s in comp.get_editor_property("senses_config")])


def aic_defaults():
    # paths prefer roads: NQF_PreferRoad (04_world_bps.py "filter") makes grass cost more than road
    hmlib.set_cdo(AIC, "DefaultNavigationFilterClass", "/Game/Hollowmere/World/NQF_PreferRoad.NQF_PreferRoad_C")
    hmlib.set_cdo(AIC, "StateTags", "(%s)" % ",".join('(TagName="AI.Rook.%s")' % s for s in STATE_TAGS))
    hmlib.set_cdo(AIC, "CmdBarks", '("Bark.Rook.CmdFollow","Bark.Rook.CmdStay","Bark.Rook.CmdAttack")')
    cdo = unreal.get_default_object(hmlib.resolve_class(AIC_C))
    print("StateTags:", len(cdo.get_editor_property("StateTags")), "CmdBarks:", [str(x) for x in cdo.get_editor_property("CmdBarks")])


AIC_JOBS = [
    ensure_bt,
    # blackboard first, tree last (the brain service ticks on search start and needs BBC - debug.md)
    F(AIC, "SetupBrain", """(fn SetupBrain (P)
  (bind r (Utilities|Casting|CastToBP_Rook :Object P)
    (:then
      (set! Rook r)
      (set! TOD (Actor|GetActorOfClass :ActorClass "$TOD_C"))
      (bind (bbc used) (AI|UseBlackboard :BlackboardAsset "$BB"))
      (set! BBC bbc)
      (bind here (Transformation|GetActorLocation :self r))
      (AI|Components|Blackboard|SetValueasFloat :self @BBC :KeyName "AttackCooldown" :FloatValue T.RookAttackCooldown)
      (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "StayLocation" :VectorValue here)
      (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "FollowLocation" :VectorValue here)
      (CallFunction|SetCommand :Cmd 0 :Bark false)
      (AI|RunBehaviorTree :BTAsset "$BT"))
    (:CastFailed)))"""),

    F(AIC, "SetCommand", """(fn SetCommand (Cmd Bark)
  (set! CurCmd Cmd)
  (AI|Components|Blackboard|SetValueasEnum :self @BBC :KeyName "Command" :EnumValue (Math|Conversions|ToByte(Integer) Cmd))
  (if (== Cmd 1)
    (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "StayLocation" :VectorValue (Transformation|GetActorLocation :self @Rook)))
  (if (!= Cmd 2)
    (AI|Components|Blackboard|ClearValue :self @BBC :KeyName "TargetActor")
    (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "TargetVisible" :BoolValue false))
  (CallFunction|UpdateStateTag)
  (if Bark
    (Class|BPHMCharacter|Say :self @Rook :EventName (Utilities|Array|Get(acopy) @CmdBarks Cmd) :Cooldown 0.0)))"""),

    F(AIC, "Think", """(fn Think ()
  (bind ok (CallFunction|FindPlayer))
  (if (not ok)
    (return))
  (CallFunction|UpdateTarget)
  (CallFunction|UpdateFollowSpot)
  (CallFunction|UpdateMovement)
  (CallFunction|UpdateSupport)
  (CallFunction|UpdateBarks)
  (CallFunction|UpdateStateTag))"""),

    # the player pawn may not exist yet when Rook is possessed (debug.md), so it is looked up here
    F(AIC, "FindPlayer", """(fn FindPlayer ()
  (Utilities|IsValid @PlayerRef
    (:"Is Valid"
      (return true))
    (:"Is Not Valid"
      (bind p (Utilities|Casting|CastToBP_Player :Object (Game|GetPlayerPawn :PlayerIndex 0))
        (:then
          (set! PlayerRef p)
          (AI|Components|Blackboard|SetValueasObject :self @BBC :KeyName "Player" :ObjectValue p)
          (Class|BPPlayer|LinkRook :self p :R @Rook)
          (return true))
        (:CastFailed
          (return false))))))"""),

    # Attack = the player's CurrentTarget (set when the player hits something), while it lives
    F(AIC, "UpdateTarget", """(fn UpdateTarget ()
  (if (!= @CurCmd 2)
    (return))
  (bind t (Class|BPPlayer|GetCurrentTarget :self @PlayerRef))
  (bind ch (Utilities|Casting|CastToBP_HMCharacter :Object t)
    (:then
      (bind alive (Class|BPHMCharacter|IsAlive :self ch))
      (bind enemy (Class|BPHMCharacter|IsEnemyOf :self @Rook :Other ch))
      (if (and alive enemy)
        (AI|Components|Blackboard|SetValueasObject :self @BBC :KeyName "TargetActor" :ObjectValue ch)
        (bind los (Controller|LineOfSightTo :self self :Other ch))
        (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "TargetVisible" :BoolValue los)
        (else
          (CallFunction|DropTarget :Killed (not alive)))))
    (:CastFailed
      (CallFunction|DropTarget :Killed false))))"""),

    F(AIC, "DropTarget", """(fn DropTarget (Killed)
  (bind cur (AI|Components|Blackboard|GetValueasObject :self @BBC :KeyName "TargetActor"))
  (Utilities|IsValid cur
    (:"Is Valid"
      (if Killed
        (Class|BPHMCharacter|Say :self @Rook :EventName "Bark.Rook.Kill" :Cooldown 4.0))
      (AI|Components|Blackboard|ClearValue :self @BBC :KeyName "TargetActor")
      (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "TargetVisible" :BoolValue false))
    (:"Is Not Valid")))"""),

    # hysteresis: keep the current spot while it is RookFollowMin-30 .. RookFollowMax+50 from the player and
    # not in front of them; only then take the newest EQS winner (no jitter between equal spots).
    # No winner (inside a small house every point fails the trace test): RookFollowMin from the player on
    # Rook's side, so he still comes close
    F(AIC, "UpdateFollowSpot", """(fn UpdateFollowSpot ()
  (bind pl (Transformation|GetActorLocation :self @PlayerRef))
  (bind cur (AI|Components|Blackboard|GetValueasVector :self @BBC :KeyName "FollowLocation"))
  (bind d (Math|Vector|Distance2D(Vector) cur pl))
  (bind front (Math|Vector|DotProduct (Transformation|GetActorForwardVector :self @PlayerRef) (Math|Vector|Normalize (- cur pl))))
  (if (and (and (>= d (- T.RookFollowMin 30.0)) (<= d (+ T.RookFollowMax 50.0))) (< front 0.3))
    (return))
  (if (AI|Components|Blackboard|IsVectorValueSet :self @BBC :KeyName "FollowCandidate")
    (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "FollowLocation"
       :VectorValue (AI|Components|Blackboard|GetValueasVector :self @BBC :KeyName "FollowCandidate"))
    (else
      (bind back (Math|Vector|Normalize (- (Transformation|GetActorLocation :self @Rook) pl)))
      (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "FollowLocation" :VectorValue (+ pl (* back T.RookFollowMin))))))"""),

    F(AIC, "UpdateMovement", """(fn UpdateMovement ()
  (if (== @CurCmd 1)
    (Class|BPHMCharacter|SetRunning :self @Rook :Run false)
    (return))
  (bind d (Math|Vector|Distance(Vector) (Transformation|GetActorLocation :self @Rook) (Transformation|GetActorLocation :self @PlayerRef)))
  (bind run (> d T.RookSprintDistance))
  (if (and run (not @bWasRunning))
    (Class|BPHMCharacter|Say :self @Rook :EventName "Bark.Rook.CatchUp" :Cooldown 20.0))
  (set! bWasRunning run)
  (Class|BPHMCharacter|SetRunning :self @Rook :Run run)
  (if (> d T.RookTeleportDistance)
    (CallFunction|TryTeleport)))"""),

    # only while nobody sees him: a NavMesh point RookTeleportBehindCamera behind the camera, then he walks in
    F(AIC, "TryTeleport", """(fn TryTeleport ()
  (bind seen (Rendering|WasActorRecentlyRendered :self @Rook :Tolerance 0.5))
  (if seen
    (return))
  (bind cam (Game|GetPlayerCameraManager :PlayerIndex 0))
  (bind cl (Camera|GetCameraLocation :self cam))
  (bind cf (Math|Vector|GetForwardVector (Camera|GetCameraRotation :self cam)))
  (bind flat (Math|Vector|Normalize (Math|Vector|MakeVector (.x cf) (.y cf) 0.0)))
  (bind want (- cl (* flat T.RookTeleportBehindCamera)))
  (bind (nav ok) (AI|Navigation|ProjectPointtoNavigation :Point want))
  (if (not ok)
    (return))
  (Transformation|Teleport :self @Rook :DestLocation (+ nav (Math|Vector|MakeVector 0.0 0.0 95.0)) :DestRotation (Transformation|GetActorRotation :self @Rook))
  (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "FollowLocation" :VectorValue nav)
  (set! ShownState 4)
  (Class|BPHMCharacter|SetAIState :self @Rook :Tag (Utilities|Array|Get(acopy) @StateTags 4)))"""),

    F(AIC, "UpdateSupport", """(fn UpdateSupport ()
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (bind ratio (Class|BPHMCharacter|HPRatio :self @PlayerRef))
  (bind alive (Class|BPHMCharacter|IsAlive :self @PlayerRef))
  (bind me (Transformation|GetActorLocation :self @Rook))
  (bind pl (Transformation|GetActorLocation :self @PlayerRef))
  (if (and alive (< ratio T.RookHealThreshold))
    (if (and (>= now @NextHeal) (< (Math|Vector|Distance(Vector) me pl) 900.0))
      (set! NextHeal (+ now T.RookHealCooldown))
      (Class|BPHMCharacter|HealBy :self @PlayerRef :Amount T.RookHealAmount)
      (Class|BPHMCharacter|Say :self @Rook :EventName "Bark.Rook.Heal" :Cooldown 0.0)
      (else
        (Class|BPHMCharacter|Say :self @Rook :EventName "Bark.Rook.PlayerLowHP" :Cooldown 20.0))))
  (if (and @bStepping (> now @StepUntil))
    (set! bStepping false)
    (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "WantsStepAside" :BoolValue false))
  (if @bStepping
    (return))
  (bind pv (Transformation|GetVelocity :self @PlayerRef))
  (bind toMe (- me pl))
  (if (and (< (Math|Vector|VectorLength toMe) T.RookStepAsideTrigger) (> (Math|Vector|VectorLength pv) 100.0))
    (bind side0 (Math|Vector|Normalize (Math|Vector|CrossProduct pv (Math|Vector|MakeVector 0.0 0.0 1.0))))
    (bind side (select (>= (Math|Vector|DotProduct side0 toMe) 0.0) side0 (* side0 -1.0)))
    (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "StepAsideLocation" :VectorValue (+ me (* side T.RookStepAsideDistance)))
    (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "WantsStepAside" :BoolValue true)
    (set! bStepping true)
    (set! StepUntil (+ now 1.5))))"""),

    F(AIC, "UpdateBarks", """(fn UpdateBarks ()
  (bind d (Math|Vector|Distance2D(Vector) (Transformation|GetActorLocation :self @PlayerRef) (Math|Vector|MakeVector $VX $VY 0.0)))
  (bind inVillage (< d $VR))
  (if (and inVillage (not @bInVillage))
    (Class|BPHMCharacter|Say :self @Rook :EventName "Bark.Rook.EnterVillage" :Cooldown 120.0))
  (set! bInVillage inVillage)
  (bind night (Class|BPTimeOfDay|IsNight :self @TOD))
  (if (!= night @bWasNight)
    (if night
      (Class|BPHMCharacter|Say :self @Rook :EventName "Bark.Rook.Night" :Cooldown 60.0)
      (else
        (Class|BPHMCharacter|Say :self @Rook :EventName "Bark.Rook.Morning" :Cooldown 60.0))))
  (set! bWasNight night))"""),

    F(AIC, "UpdateStateTag", """(fn UpdateStateTag ()
  (bind idx (select @bStepping 3 @CurCmd))
  (if (!= idx @ShownState)
    (set! ShownState idx)
    (Class|BPHMCharacter|SetAIState :self @Rook :Tag (Utilities|Array|Get(acopy) @StateTags idx))))"""),

    F(AIC, "HandlePerception", """(fn HandlePerception (Actor Stimulus)
  (bind (age expAge strength loc recv tag sensed) (Utilities|Struct|BreakAIStimulus Stimulus))
  (if (not sensed)
    (return))
  (bind ch (Utilities|Casting|CastToBP_HMCharacter :Object Actor)
    (:then
      (bind enemy (Class|BPHMCharacter|IsEnemyOf :self @Rook :Other ch))
      (if enemy
        (if (== (Class|BPHMCharacter|GetSpeakerId :self ch) "Warden")
          (Class|BPHMCharacter|Say :self @Rook :EventName "Bark.Rook.SeeBoss" :Cooldown 60.0)
          (else
            (Class|BPHMCharacter|Say :self @Rook :EventName "Bark.Rook.SeeBandits" :Cooldown 45.0)))))
    (:CastFailed)))"""),

    EG(AIC, """(event EventOnPossess (PossessedPawn)
  (CallFunction|SetupBrain :P PossessedPawn))"""),
    aic_glue,
    CMP(AIC),
    aic_defaults,
    perception_config,
]


# ----------------------------------------------------------------------------- custom BT node
NODE_JOBS = [
    EG(node("BTS_RookBrain"), """(event AI|EventReceiveTickAI (OwnerController ControlledPawn DeltaSeconds)
  (bind c (Utilities|Casting|CastToAIC_Rook :Object OwnerController)
    (:then
      (Class|AICRook|Think :self c))
    (:CastFailed)))"""),
    CMP(node("BTS_RookBrain")),
]


# ----------------------------------------------------------------------------- EQS
def ctx(name):
    if name in ("Querier", "Item"):
        return "/Script/CoreUObject.Class'/Script/AIModule.EnvQueryContext_%s'" % name
    return "/Script/CoreUObject.Class'%s/%s.%s_C'" % (SH, name, name)


def direction(frm=None, to=None, rot=None):
    """FEnvDirection text: TwoPoints frm->to, or Rotation of a context."""
    if rot:
        return '(Rotation="%s",DirMode=Rotation)' % ctx(rot)
    return '(LineFrom="%s",LineTo="%s",DirMode=TwoPoints)' % (ctx(frm), ctx(to))


def tune(n):
    return float(unreal.load_asset(DA).get_editor_property(n))


DP_KEYS = ("BoolValue", "TraceFromContext", "PathFromContext", "SkipUnreachable")
NAV_PROJECTION = "(TraceMode=Navigation,ProjectDown=1024.000000,ProjectUp=1024.000000,PostProjectionVerticalOffset=0.000000)"
PATH_OK = ("EnvQueryTest_Pathfinding", {"TestMode": "PathExist", "TestPurpose": "Filter", "FilterType": "Match",
                                        "BoolValue": "True"})
CLOSE_TO_ME = ("EnvQueryTest_Distance", {"TestPurpose": "Score", "ScoringEquation": "InverseLinear"})


def eqs_set(path, nodep, props):
    for k, v in props.items():
        if (isinstance(v, (int, float)) and not isinstance(v, bool)) or k in DP_KEYS:
            r = EQS.set_data_provider_value(path, nodep, k, str(v))
        else:
            r = EQS.set_property_value(path, nodep, k, str(v))
        if not getattr(r, "success", True):
            print("  !! eqs", path.rsplit("/", 1)[-1], nodep, k, v, getattr(r, "error", getattr(r, "error_message", r)))


def query(name, gen, gprops, tests):
    """Same builder as 09_bandits.py, in the Rook folder."""
    def job():
        path = RD + "/" + name
        if not exists(path):
            err = EQS.create_query(path)
            if err:
                print("  !! create", name, err)
        old = len(json.loads(EQS.get_query(path)).get("options", []))
        opt = EQS.add_option(path, gen, 0)
        for _ in range(old):
            err = EQS.remove_option(path, "Option[1]")
            if err:
                print("  !! remove option", name, err)
        eqs_set(path, opt, dict(gprops, ProjectionData=NAV_PROJECTION))
        for cls, props in tests:
            tp = EQS.add_test(path, opt, cls)
            eqs_set(path, tp, props)
        EQS.compile_and_save(path)
        problems = EQS.validate_query(path)
        print("EQS", name, "->", "ok" if not problems else list(problems))
    return job


def eqs_jobs():
    return [
        # behind the player's shoulder line, visible from the player, reachable, not between the camera and the
        # player (or in front of the player in view), not near a NoStand zone; closest to Rook wins
        query("EQS_FollowSpot", "EnvQueryGenerator_Donut",
              {"Center": ctx("EQC_Player"), "InnerRadius": tune("RookFollowMin"), "OuterRadius": tune("RookFollowMax"),
               "NumberOfRings": 2, "PointsPerRing": 12},
              [("EnvQueryTest_Dot", {"LineA": direction(rot="EQC_Player"), "LineB": direction("EQC_Player", "Item"),
                                     "TestMode": "Dot2D", "TestPurpose": "Filter", "FilterType": "Maximum",
                                     "FloatValueMax": 0.2}),
               ("EnvQueryTest_Dot", {"LineA": direction("EQC_Camera", "EQC_Player"), "LineB": direction("EQC_Camera", "Item"),
                                     "TestMode": "Dot2D", "TestPurpose": "Filter", "FilterType": "Maximum",
                                     "FloatValueMax": 0.9}),
               ("EnvQueryTest_Trace", {"Context": ctx("EQC_Player"), "TestPurpose": "Filter", "BoolValue": "False",
                                       "ItemHeightOffset": 90.0, "ContextHeightOffset": 60.0}),
               ("EnvQueryTest_Distance", {"DistanceTo": ctx("EQC_NoStand"), "TestPurpose": "Filter",
                                          "FilterType": "Minimum", "FloatValueMin": 300.0,
                                          "MultipleContextFilterOp": "AllPass"}),
               PATH_OK,
               ("EnvQueryTest_Distance", {"TestPurpose": "Score", "ScoringEquation": "InverseLinear",
                                          "ScoringFactor": 0.5}),
               # beside the player and close to them beats straight behind: the camera sits ~4 m behind the
               # player, so a spot behind the player (or 5 m to the side) is off screen
               ("EnvQueryTest_Dot", {"LineA": direction(rot="EQC_Player"), "LineB": direction("EQC_Player", "Item"),
                                     "TestMode": "Dot2D", "bAbsoluteValue": "True", "TestPurpose": "Score",
                                     "ScoringEquation": "InverseLinear"}),
               ("EnvQueryTest_Distance", {"DistanceTo": ctx("EQC_Player"), "TestPurpose": "Score",
                                          "ScoringEquation": "InverseLinear"})]),
        # RookAssistMin..Max from the target, line of sight to it, off the player's line of fire. The angle is
        # measured at the TARGET (target->player vs target->item): measured at the player, every point around a
        # far target lies within a few degrees of the line and the query found nothing (debug.md)
        query("EQS_RookCombatSpot", "EnvQueryGenerator_Donut",
              {"Center": ctx("EQC_Target"), "InnerRadius": tune("RookAssistMin"), "OuterRadius": tune("RookAssistMax"),
               "NumberOfRings": 2, "PointsPerRing": 14},
              [("EnvQueryTest_Trace", {"Context": ctx("EQC_Target"), "TestPurpose": "Filter", "BoolValue": "False",
                                       "ItemHeightOffset": 150.0, "ContextHeightOffset": 0.0}),
               ("EnvQueryTest_Dot", {"LineA": direction("EQC_Target", "EQC_Player"), "LineB": direction("EQC_Target", "Item"),
                                     "TestMode": "Dot2D", "TestPurpose": "Filter", "FilterType": "Maximum",
                                     "FloatValueMax": 0.5}),
               PATH_OK, CLOSE_TO_ME]),
    ]


def eqs_check():
    """Print the Dot tests' directions back, to see the struct text was taken."""
    for name in ("EQS_FollowSpot", "EQS_RookCombatSpot"):
        q = json.loads(EQS.get_query(RD + "/" + name))
        for o in q.get("options", []):
            for t in o.get("tests", []):
                txt = json.dumps(t)
                if "Dot" in txt:
                    print(name, txt[:400])


# ----------------------------------------------------------------------------- behavior tree
def eqs_task(name, key):
    q = "%s/%s.%s" % (RD, name, name)
    return N("BTTask_RunEQSQuery",
             props={"EQSRequest": "(QueryTemplate=\"/Script/AIModule.EnvQuery'%s'\",RunMode=SingleResult)" % q},
             keys={"BlackboardKey": key})


def eqs_service(name, key, interval):
    q = "%s/%s.%s" % (RD, name, name)
    return ("BTService_RunEQS", {"EQSRequest": "(QueryTemplate=\"/Script/AIModule.EnvQuery'%s'\",RunMode=SingleResult)" % q,
                                 "Interval": str(interval), "RandomDeviation": "0.05"},
            {"BlackboardKey": key})


def follow_move():
    # bObserveBlackboardValue cannot be set through the tool (it reports "not editable"), so a new spot is
    # picked up when this move ends and the sequence loops (Wait 0.3)
    return ab.move("FollowLocation", 60.0)


def tree():
    return N("BTComposite_Selector", "Companion",
             svcs=[ab.service("BTS_RookBrain_C", 0.25, 0.05, tick_on_start=True)],
             kids=[
                 # the player walked into Rook: side step (WantsStepAside is cleared by AIC_Rook after 1.5 s)
                 N("BTComposite_Sequence", "StepAside", decos=[ab.bbd("WantsStepAside", "Set")],
                   kids=[ab.move("StepAsideLocation", 40.0), ab.wait(0.5)]),
                 # command 3: shoot the player's target from a spot off the player's line of fire
                 N("BTComposite_Sequence", "Attack", decos=[ab.bbd("Command", 2), ab.bbd("TargetActor", "Set")],
                   svcs=[("BTS_FocusTarget_C", {"Interval": "0.15", "RandomDeviation": "0.0"}, {})],
                   kids=[eqs_task("EQS_RookCombatSpot", "CombatLocation"), ab.move("CombatLocation", 100.0, strafe=True),
                         ab.face("TargetActor"),
                         N("BTT_ShootArrow_C", props={"UseRookDamage": "True", "MissFirst": "False"}),
                         ab.wait(1.5, 0.0, "AttackCooldown")]),
                 # command 2: hold the spot where the command was given
                 N("BTComposite_Sequence", "Stay", decos=[ab.bbd("Command", 1)],
                   kids=[ab.move("StayLocation", 60.0), ab.wait(1.0)]),
                 # command 1 (and Attack without a target): EQS follow spot, re-queried by the service
                 N("BTComposite_Sequence", "Follow",
                   svcs=[eqs_service("EQS_FollowSpot", "FollowCandidate", tune("RookFollowRequery"))],
                   kids=[follow_move(), ab.wait(0.3)]),
                 ab.wait(0.5),
             ])


TB = ab.TreeBuilder(BT, BB, tree)


# ----------------------------------------------------------------------------- placement
def place():
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if a.get_actor_label() == "Rook":
            eas.destroy_actor(a)
    starts = [a for a in eas.get_all_level_actors() if isinstance(a, unreal.PlayerStart)]
    if not starts:
        print("  !! no PlayerStart")
        return
    ps = starts[0]
    loc, rot = ps.get_actor_location(), ps.get_actor_rotation()
    # beside the player and a little behind: a valid follow spot (2.2-5.5 m, not in front of the player) that
    # is in view. 3 m behind put him next to the camera, filling the right edge of the screen at the start.
    p = loc - rot.get_forward_vector() * 50.0 + rot.get_right_vector() * 250.0
    z = hm_world.height(p.x / 100.0, p.y / 100.0) * 100.0 + 95.0
    a = eas.spawn_actor_from_class(hmlib.resolve_class(ROOK_C), unreal.Vector(p.x, p.y, z), rot)
    a.set_actor_label("Rook")
    a.set_folder_path("AI/Rook")
    print("Rook at", a.get_actor_location(), "player start", loc)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()


STEPS = {
    "assets": [make_assets],
    "bb": [make_bb],
    "sigs": [sig_pawn, sig_aic, sig_nodes],
    "ctx": CTX_JOBS,
    "pawn": PAWN_JOBS,
    "aic": AIC_JOBS,
    "nodes": NODE_JOBS,
    "eqs": eqs_jobs() + [eqs_check],
    "bt": TB.jobs(),
    "place": [place],
}

hmlib.run_steps(STEPS, list(globals().get("HM_STEPS") or []))
