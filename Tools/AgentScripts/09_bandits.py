"""Layer 5 - bandits.
BB_Bandit, BT_Bandit + 9 custom Blueprint nodes (BTT_SetAlertState, BTT_PickPatrolPoint, BTT_MeleeAttack,
BTT_ShootArrow, BTT_Bark, BTT_ResolveSuspicion, BTS_BanditSenses, BTS_FocusTarget, BTD_HasAttackToken),
EQS contexts + queries,
AIC_Bandit (sight / hearing / damage perception), BP_Bandit + BP_BanditArcher, placement (5 camp + 2 road).

Steps (run with the resumable driver): assets sigs ctx pawn aic nodes eqs bt place
Every step is a list of small jobs so one editor call stays inside the 30 s Python limit.
Idempotent: graph jobs wipe what they rewrite, the tree and the queries are rebuilt from scratch.

State numbers follow E_AlertState: 0 Patrol, 1 Suspicious, 2 Investigate, 3 Combat, 4 Search, 5 Return, 6 Retreat.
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
import hm_data  # noqa: E402
importlib.reload(hmlib)
importlib.reload(dsl)
importlib.reload(hm_data)

BS = unreal.BlueprintService
BTS = unreal.BehaviorTreeService
BBS = unreal.BlackboardService
EQS = unreal.EnvQueryService

CH = "/Game/Hollowmere/Characters"
CORE = "/Game/Hollowmere/Core"
DATA = "/Game/Hollowmere/Data"
AI = "/Game/Hollowmere/AI"
SH = AI + "/Shared"
BD = AI + "/Bandit"
DA = DATA + "/DA_AITuning.DA_AITuning"

BB = BD + "/BB_Bandit"
BT = BD + "/BT_Bandit"
AIC = BD + "/AIC_Bandit"
BASE = CH + "/BP_HMCharacter"
BANDIT = CH + "/BP_Bandit"
ARCHER = CH + "/BP_BanditArcher"
GM = CORE + "/BP_HollowGameMode"
PROJ = CORE + "/BP_Projectile"


def cpath(p):
    return p + "." + p.rsplit("/", 1)[-1] + "_C"


CHAR_C, BANDIT_C, ARCHER_C, AIC_C, PROJ_C = map(cpath, (BASE, BANDIT, ARCHER, AIC, PROJ))

NODES = {
    "BTT_SetAlertState": "/Script/AIModule.BTTask_BlueprintBase",
    "BTT_PickPatrolPoint": "/Script/AIModule.BTTask_BlueprintBase",
    "BTT_MeleeAttack": "/Script/AIModule.BTTask_BlueprintBase",
    "BTT_ShootArrow": "/Script/AIModule.BTTask_BlueprintBase",
    "BTT_Bark": "/Script/AIModule.BTTask_BlueprintBase",
    "BTT_ResolveSuspicion": "/Script/AIModule.BTTask_BlueprintBase",
    "BTS_BanditSenses": "/Script/AIModule.BTService_BlueprintBase",
    "BTS_FocusTarget": "/Script/AIModule.BTService_BlueprintBase",
    "BTD_HasAttackToken": "/Script/AIModule.BTDecorator_BlueprintBase",
}
CONTEXTS = ("EQC_Player", "EQC_Target", "EQC_LastKnown")
STATES = hm_data.ENUMS["E_AlertState"]


def node(n):
    return BD + "/" + n


# ----------------------------------------------------------------------------- small helpers
def write(bp, graph_name, code):
    err = dsl.write(bp, graph_name, code)
    print("DSL", bp.rsplit("/", 1)[-1], graph_name, "->", "ok" if err is None else err)
    return err is None


def F(bp, name, code, ins=(), outs=()):
    """Job: (re)write one function body (signature created by the sigs step)."""
    def job():
        hmlib.func(bp, name, ins, outs, strict=bool(ins or outs))
        hmlib.wipe(bp, name)
        write(bp, name, code)
    return job


def O(bp, name, code):
    """Job: override a parent function / implementable event that has outputs, then write its body."""
    def job():
        if not BS.function_exists(bp, name) or not [g for g in dsl.graphs(bp) if g.endswith(":" + name)]:
            BS.override_function(bp, name)
        hmlib.wipe(bp, name)
        write(bp, name, code)
    return job


def OF(bp, name, code):
    """Job: function-graph override of an inherited implementable event that has OUT params
    (BlueprintService.override_function turns those into event nodes, which cannot return anything)."""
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


def exists(p):
    return unreal.EditorAssetLibrary.does_asset_exist(p)


# ----------------------------------------------------------------------------- assets
BB_KEYS = (
    ("TargetActor", "Object", "Enemy the bandit is fighting (player or Rook)"),
    ("AlertState", "Enum", "E_AlertState - Patrol/Suspicious/Investigate/Combat/Search/Return/Retreat"),
    ("TargetVisible", "Bool", "Sight currently reports TargetActor"),
    ("LastKnownLocation", "Vector", "Where the target was last seen or heard - never the real position"),
    ("StimulusLocation", "Vector", "Where the last noise / far sighting came from"),
    ("HomeLocation", "Vector", "Spawn point, used by Return"),
    ("PatrolLocation", "Vector", "Current patrol waypoint (BTT_PickPatrolPoint)"),
    ("MoveLocation", "Vector", "Result of the last EQS query"),
    ("IsArcher", "Bool", "Archer branch instead of melee"),
    ("NeedCover", "Bool", "Hit without an attack token - go to EQS_Cover"),
    ("WantsRetreat", "Bool", "HP below RetreatHealthPct and no ally near"),
    ("SuspiciousTime", "Float", "DA_AITuning.BanditSuspiciousTime"),
    ("CoverHoldTime", "Float", "DA_AITuning.BanditCoverHoldTime"),
    ("ArcherFireInterval", "Float", "DA_AITuning.ArcherFireInterval"),
    ("MeleeAcceptRadius", "Float", "DA_AITuning.BanditMeleeRange - 60"),
)


def _kname(k):
    for a in ("key_name", "name", "entry_name"):
        v = getattr(k, a, None)
        if v:
            return str(v)
    return str(k)


def make_assets():
    hmlib.ensure_dirs(AI, SH, BD)
    for p in (BD + "/BT_Probe", SH + "/EQS_Probe"):
        if exists(p):
            unreal.EditorAssetLibrary.delete_asset(p)
    for n, parent in NODES.items():
        hmlib.create_bp(node(n), parent)
    for n in CONTEXTS:
        hmlib.create_bp(SH + "/" + n, "/Script/AIModule.EnvQueryContext_BlueprintBase")
    hmlib.create_bp(AIC, "/Script/AIModule.AIController")
    hmlib.create_bp(BANDIT, CHAR_C)
    hmlib.create_bp(ARCHER, BANDIT_C)


def make_bb():
    if not exists(BB):
        BBS.create_blackboard(BB)
    have = {_kname(k) for k in BBS.get_blackboard_keys(BB)}
    for n, t, doc in BB_KEYS:
        if n not in have:
            err = BBS.add_blackboard_key(BB, n, t)
            if err:
                print("  !! bb key", n, err)
        BBS.set_blackboard_key_metadata(BB, n, "Hollowmere", doc)
    for n, cls in (("TargetActor", "/Script/Engine.Actor"), ("AlertState", DATA + "/E_AlertState.E_AlertState")):
        err = BBS.set_blackboard_key_object_class(BB, n, cls)
        if err:
            print("  !! bb class", n, err)
    print("BB keys:", sorted(_kname(k) for k in BBS.get_blackboard_keys(BB)))


# ----------------------------------------------------------------------------- signatures
AIC_FUNCS = (("SetupBrain", (("P", "Pawn"),), ()),
             ("SetAlert", (("NewState", "int"),), ()),
             ("HandlePerception", (("Actor", "Actor"), ("Stimulus", "FAIStimulus")), ()),
             ("HandleSight", (("Who", "Actor"), ("Sensed", "bool"), ("Loc", "FVector")), ()),
             ("OnSeeEnemy", (("Dist", "float"), ("Loc", "FVector")), ()),
             ("HandleNoise", (("Who", "Actor"), ("Tag", "name"), ("Loc", "FVector")), ()),
             ("HandleHit", (("Who", "Actor"),), ()),
             ("PlayerInBush", (("P", "Actor"),), (("In", "bool"),)),
             ("SpotInBush", (("P", "Actor"),), ()),
             ("AlertAllies", (), ()),
             ("JoinFight", (("T", "Actor"), ("Loc", "FVector")), ()))


def sig_pawns():
    hmlib.var(BASE, "FiredOnce", "bool", "false")
    hmlib.func(BASE, "ShootAt", [("Target", "Actor"), ("Damage", "float"), ("Kind", "int"), ("Speed", "float"),
                                 ("MissFirst", "bool")], strict=True)
    hmlib.compile_bp(BASE, quiet=True)
    hmlib.var(BANDIT, "PatrolPoints", "Actor", array=True, editable=True)
    hmlib.var(BANDIT, "PatrolIndex", "int", "-1")
    hmlib.var(BANDIT, "Archer", "bool", "false", editable=True)
    hmlib.var(BANDIT, "SwingTarget", "BP_HMCharacter_C")
    hmlib.func(BANDIT, "NextPatrolPoint", (), [("Point", "FVector")], strict=True)
    hmlib.func(BANDIT, "MeleeSwing", [("Target", "BP_HMCharacter_C")], strict=True)
    hmlib.func(BANDIT, "MeleeHit", strict=True)
    hmlib.compile_bp(BANDIT, quiet=True)


def sig_aic():
    for n, t, d in (("Tuning", "PDA_AITuning_C", DA), ("Bandit", "BP_Bandit_C", ""), ("BBC", "BlackboardComponent", ""),
                    ("GM", "BP_HollowGameMode_C", ""), ("Alert", "int", "-1"), ("LastSeenTime", "float", "-100.0"),
                    ("SearchEndTime", "float", "0.0"), ("bJoining", "bool", "false")):
        hmlib.var(AIC, n, t, d)
    hmlib.var(AIC, "StateTags", "FGameplayTag", array=True)
    hmlib.var(AIC, "StateBarks", "name", array=True)
    hmlib.comp(AIC, "AIPerceptionComponent", "Perception")
    for f, ins, outs in AIC_FUNCS:
        hmlib.func(AIC, f, ins, outs, strict=True)
    hmlib.compile_bp(AIC, quiet=True)


def sig_nodes():
    for n in NODES:
        hmlib.var(node(n), "Tuning", "PDA_AITuning_C", DA)
    hmlib.var(node("BTT_SetAlertState"), "NewState", "int", "0", editable=True)
    hmlib.var(node("BTT_SetAlertState"), "ClearNeedCover", "bool", "false", editable=True)
    hmlib.var(node("BTT_SetAlertState"), "ClearRetreat", "bool", "false", editable=True)
    hmlib.var(node("BTT_Bark"), "BarkName", "name", "None", editable=True)
    hmlib.var(node("BTT_Bark"), "Cooldown", "float", "8.0", editable=True)
    hmlib.var(node("BTT_ShootArrow"), "MissFirst", "bool", "true", editable=True)
    hmlib.var(node("BTT_ShootArrow"), "UseRookDamage", "bool", "false", editable=True)
    hmlib.func(node("BTS_BanditSenses"), "Sense", [("C", "AIC_Bandit_C")], strict=True)
    hmlib.func(node("BTS_BanditSenses"), "CheckTarget", [("C", "AIC_Bandit_C")], strict=True)
    hmlib.func(node("BTS_BanditSenses"), "AllyNear", [("B", "BP_Bandit_C")], [("Near", "bool")], strict=True)
    for n in NODES:
        hmlib.compile_bp(node(n), quiet=True)


SIGS = [sig_pawns, sig_aic, sig_nodes]


# ----------------------------------------------------------------------------- EQS contexts
CTX_JOBS = [
    OF(SH + "/EQC_Player", "ProvideSingleActor", """(fn ProvideSingleActor (QuerierObject QuerierActor)
  (return (Game|GetPlayerPawn :PlayerIndex 0)))"""),
    OF(SH + "/EQC_Target", "ProvideSingleActor", """(fn ProvideSingleActor (QuerierObject QuerierActor)
  (bind o (AI|Components|Blackboard|GetValueasObject :self (AI|GetBlackboard :Target QuerierActor) :KeyName "TargetActor"))
  (bind a (Utilities|Casting|CastToActor :Object o)
    (:then
      (return a))
    (:CastFailed
      (return (Game|GetPlayerPawn :PlayerIndex 0)))))"""),
    OF(SH + "/EQC_LastKnown", "ProvideSingleLocation", """(fn ProvideSingleLocation (QuerierObject QuerierActor)
  (return (AI|Components|Blackboard|GetValueasVector :self (AI|GetBlackboard :Target QuerierActor) :KeyName "LastKnownLocation")))"""),
    CMP(SH + "/EQC_Player"), CMP(SH + "/EQC_Target"), CMP(SH + "/EQC_LastKnown"),
]


# ----------------------------------------------------------------------------- pawns
def bandit_defaults():
    # A child BP keeps its own copy of every default it was created with: setting a value on BP_Bandit's
    # CDO later does NOT reach BP_BanditArcher (its Team stayed 2 = neutral, so it never saw the player as an
    # enemy, and its controller stayed a plain AIController). So every shared default is written to both.
    shared = (("AIControllerClass", AIC_C), ("AutoPossessAI", "PlacedInWorldOrSpawned"), ("Team", "1"),
              ("SpeakerId", "Bandit"))
    own = {BANDIT: (("Archer", "False"), ("DisplayName", 'NSLOCTEXT("Hollowmere", "BanditName", "Bandit")'),
                    ("BodyColor", "(R=0.42,G=0.07,B=0.05,A=1.0)")),
           ARCHER: (("Archer", "True"), ("DisplayName", 'NSLOCTEXT("Hollowmere", "ArcherName", "Bandit Archer")'),
                    ("BodyColor", "(R=0.30,G=0.22,B=0.06,A=1.0)"))}
    for bp in (BANDIT, ARCHER):
        hmlib.compile_bp(bp, quiet=True)
        for k, v in shared + own[bp]:
            hmlib.set_cdo(bp, k, v)
        hmlib.compile_bp(bp, quiet=True)
    for bp in (BANDIT, ARCHER):
        cdo = unreal.get_default_object(unreal.load_class(None, cpath(bp)))
        print("defaults", bp.rsplit("/", 1)[-1], "team", cdo.get_editor_property("Team"), "archer", cdo.get_editor_property("Archer"),
              "aic", cdo.get_editor_property("ai_controller_class").get_name())


PAWN_JOBS = [
    # shared by bandit archers and Rook (BTT_ShootArrow)
    F(BASE, "ShootAt", """(fn ShootAt (Target Damage Kind Speed MissFirst)
  (bind start (+ (Transformation|GetActorLocation) (Math|Vector|MakeVector 0.0 0.0 50.0)))
  (bind miss (and MissFirst (not @FiredOnce)))
  (bind aim (+ (Transformation|GetActorLocation :self Target) (Math|Vector|MakeVector 0.0 0.0 (select miss 230.0 20.0))))
  (bind rot (Math|Rotator|FindLookatRotation start aim))
  (Transformation|SetActorRotation :NewRotation (Math|Rotator|MakeRotator :Roll 0.0 :Pitch 0.0 :Yaw (.yaw rot)))
  (CallFunction|EmitNoise :Tag "Combat" :Range T.CombatNoiseRange)
  (bind spawned (Game|SpawnActorfromClass :Class "%s"
     :SpawnTransform (Math|Transform|MakeTransform :Location start :Rotation rot)
     :CollisionHandlingOverride "AlwaysSpawn" :Owner self))
  (bind pr (Utilities|Casting|CastToBP_Projectile :Object spawned)
    (:then
      (Class|BPProjectile|Launch :self pr :Dmg Damage :TeamIn @Team :KindIn Kind :SpeedIn Speed :GravityIn 0.0)
      (set! FiredOnce true))
    (:CastFailed)))""" % PROJ_C),
    CMP(BASE),

    F(BANDIT, "NextPatrolPoint", """(fn NextPatrolPoint ()
  (bind n (Utilities|Array|Length @PatrolPoints))
  (if (> n 0)
    (set! PatrolIndex (Math|Integer|%(Integer) (+ @PatrolIndex 1) n))
    (return (Transformation|GetActorLocation :self (Utilities|Array|Get(acopy) @PatrolPoints @PatrolIndex))))
  (bind (pt ok) (AI|Navigation|GetRandomReachablePointinRadius :Origin @HomeLocation :Radius 600.0))
  (return (select ok pt @HomeLocation)))"""),

    F(BANDIT, "MeleeSwing", """(fn MeleeSwing (Target)
  (bind rot (Math|Rotator|FindLookatRotation (Transformation|GetActorLocation) (Transformation|GetActorLocation :self Target)))
  (Transformation|SetActorRotation :NewRotation (Math|Rotator|MakeRotator :Roll 0.0 :Pitch 0.0 :Yaw (.yaw rot)))
  (Animation|PlayAnimMontage :AnimMontage "/Game/Hollowmere/Anim/AM_Lunge.AM_Lunge" :InPlayRate 1.3)
  (CallFunction|EmitNoise :Tag "Combat" :Range T.CombatNoiseRange)
  (set! SwingTarget Target)
  (Utilities|Time|SetTimerbyFunctionName :Object self :FunctionName "MeleeHit" :Time 0.35 :bLooping false))"""),

    F(BANDIT, "MeleeHit", """(fn MeleeHit ()
  (if (not (CallFunction|IsAlive))
    (return))
  (if (not (CallFunction|IsAlive :self @SwingTarget))
    (return))
  (if (< (Math|Vector|Distance(Vector) (Transformation|GetActorLocation) (Transformation|GetActorLocation :self @SwingTarget))
         (+ T.BanditMeleeRange 70.0))
    (Game|Damage|ApplyDamage :DamagedActor @SwingTarget :BaseDamage T.BanditMeleeDamage :DamageCauser self)))"""),

    O(BANDIT, "OnSetup", """(fn OnSetup ()
  (set! MaxHP (select @Archer T.ArcherHP T.BanditHP))
  (set! HP (select @Archer T.ArcherHP T.BanditHP))
  (set! WalkSpeed T.BanditPatrolSpeed)
  (set! RunSpeed T.BanditCombatSpeed)
  (CallFunction|SetRunning :Run false))"""),

    O(BANDIT, "OnHurt", """(fn OnHurt (Damage Causer)
  (CallFunction|Say :EventName "Bark.Bandit.Hit" :Cooldown 4.0))"""),

    O(BANDIT, "OnDeath", """(fn OnDeath (Killer)
  (CallFunction|Ragdoll)
  (bind g (Utilities|Casting|CastToBP_HollowGameMode :Object (Game|GetGameMode))
    (:then
      (Class|BPHollowGameMode|ReleaseToken :self g :Requester self))
    (:CastFailed)))"""),
    CMP(BANDIT),
    bandit_defaults,
]


# ----------------------------------------------------------------------------- controller
def aic_glue():
    """OnTargetPerceptionUpdated (component bound event) -> HandlePerception. The DSL cannot create
    component bound events, so the two nodes are created by spawner key and wired by hand."""
    bp, g = AIC, "EventGraph"
    ev = BS.create_component_bound_event(bp, g, "Perception", "OnTargetPerceptionUpdated", 0.0, 400.0)
    call = BS.create_node_by_key(bp, g, "FUNC AIC_Bandit_C::HandlePerception", 420.0, 400.0)
    if not ev or not call:
        print("  !! glue node failed", ev, call)
        return
    key = "Perception.OnTargetPerceptionUpdated"
    for a, b in (("then", "execute"), ("Actor", "Actor"), ("Stimulus", "Stimulus")):
        if not BS.connect_nodes(bp, g, ev, a, call, b):
            print("  !! connect", a, "->", b)
    print("perception glue:", key)


def perception_config():
    """Sense configs live on the AIPerception component template; DA_AITuning is the source of the numbers
    (sync_tuning.py re-runs this)."""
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
    da = unreal.load_asset(DA)

    def t(n):
        return float(da.get_editor_property(n))

    aff = unreal.AISenseAffiliationFilter()
    for f in ("detect_enemies", "detect_neutrals", "detect_friendlies"):
        aff.set_editor_property(f, True)
    sight = unreal.new_object(unreal.AISenseConfig_Sight, comp)
    sight.set_editor_property("sight_radius", t("BanditSightRadius"))
    sight.set_editor_property("lose_sight_radius", t("BanditLoseSightRadius"))
    sight.set_editor_property("peripheral_vision_angle_degrees", t("BanditHalfAngle"))
    sight.set_editor_property("detection_by_affiliation", aff)
    sight.set_editor_property("max_age", t("BanditMaxAge"))
    sight.set_editor_property("auto_success_range_from_last_seen_location", t("BanditAutoSeeRange"))
    sight.set_editor_property("point_of_view_backward_offset", t("BanditSightBackOffset"))
    sight.set_editor_property("near_clipping_radius", t("BanditSightNearClip"))
    hearing = unreal.new_object(unreal.AISenseConfig_Hearing, comp)
    hearing.set_editor_property("hearing_range", t("BanditHearingRange"))
    hearing.set_editor_property("detection_by_affiliation", aff)
    hearing.set_editor_property("max_age", 3.0)
    damage = unreal.new_object(unreal.AISenseConfig_Damage, comp)
    damage.set_editor_property("max_age", 5.0)
    comp.modify()
    comp.set_editor_property("senses_config", [sight, hearing, damage])
    comp.set_editor_property("dominant_sense", unreal.AISense_Sight.static_class())
    unreal.BlueprintEditorLibrary.compile_blueprint(b)
    hmlib.save(AIC)
    got = [type(s).__name__ for s in comp.get_editor_property("senses_config")]
    print("perception senses:", got, "sight r =", sight.get_editor_property("sight_radius"))


def aic_defaults():
    tags = ",".join('(TagName="AI.State.%s")' % s for s in STATES)
    hmlib.set_cdo(AIC, "StateTags", "(%s)" % tags)
    barks = ",".join("None" if s == "Patrol" else '"Bark.Bandit.%s"' % s for s in STATES)
    hmlib.set_cdo(AIC, "StateBarks", "(%s)" % barks)
    cdo = unreal.get_default_object(hmlib.resolve_class(AIC_C))
    print("StateTags:", [str(x) for x in cdo.get_editor_property("StateTags")][:2], "...",
          "StateBarks:", [str(x) for x in cdo.get_editor_property("StateBarks")])


AIC_JOBS = [
    F(AIC, "SetupBrain", """(fn SetupBrain (P)
  (bind b (Utilities|Casting|CastToBP_Bandit :Object P)
    (:then
      (set! Bandit b)
      (AI|RunBehaviorTree :BTAsset "%s")
      (set! BBC (AI|GetBlackboard :Target self))
      (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "HomeLocation" :VectorValue (Transformation|GetActorLocation :self b))
      (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "IsArcher" :BoolValue (Class|BPBandit|GetArcher :self b))
      (AI|Components|Blackboard|SetValueasFloat :self @BBC :KeyName "SuspiciousTime" :FloatValue T.BanditSuspiciousTime)
      (AI|Components|Blackboard|SetValueasFloat :self @BBC :KeyName "CoverHoldTime" :FloatValue T.BanditCoverHoldTime)
      (AI|Components|Blackboard|SetValueasFloat :self @BBC :KeyName "ArcherFireInterval" :FloatValue T.ArcherFireInterval)
      (AI|Components|Blackboard|SetValueasFloat :self @BBC :KeyName "MeleeAcceptRadius" :FloatValue (- T.BanditMeleeRange 60.0))
      (CallFunction|SetAlert :NewState 0)
      (bind g (Utilities|Casting|CastToBP_HollowGameMode :Object (Game|GetGameMode))
        (:then
          (set! GM g))
        (:CastFailed)))
    (:CastFailed)))""" % (BT + "." + BT.rsplit("/", 1)[-1])),

    F(AIC, "SetAlert", """(fn SetAlert (NewState)
  (if (== NewState @Alert)
    (return))
  ; a retreating bandit leaves Retreat only through Return (the BT's last retreat step): the hit that
  ; started the retreat arrives a moment later and used to flip the state back to Combat
  (if (and (== @Alert 6) (!= NewState 5))
    (return))
  ; starting a fight: shout, and call the squad (unless this bandit was itself called). Both happen before
  ; Alert is set: a pure bind of (!= @Alert 3) is re-read when used, so after the set it was always false
  (if (and (== NewState 3) (!= @Alert 3))
    (Class|BPHMCharacter|EmitNoise :self @Bandit :Tag "Alert" :Range T.AlertNoiseRange))
  (if (and (and (== NewState 3) (!= @Alert 3)) (not @bJoining))
    (CallFunction|AlertAllies))
  (set! Alert NewState)
  (AI|Components|Blackboard|SetValueasEnum :self @BBC :KeyName "AlertState" :EnumValue (Math|Conversions|ToByte(Integer) NewState))
  (Class|BPHMCharacter|SetAIState :self @Bandit :Tag (Utilities|Array|Get(acopy) @StateTags NewState))
  (Class|BPHMCharacter|Say :self @Bandit :EventName (Utilities|Array|Get(acopy) @StateBarks NewState) :Cooldown 3.0)
  (Class|BPHMCharacter|SetRunning :self @Bandit :Run (or (== NewState 3) (== NewState 6)))
  (if (!= NewState 3)
    (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "NeedCover" :BoolValue false))
  (if (== NewState 4)
    (set! SearchEndTime (+ (Utilities|Time|GetGameTimeinSeconds) T.BanditSearchTime)))
  (if (== NewState 0)
    (AI|Components|Blackboard|ClearValue :self @BBC :KeyName "TargetActor")
    (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "TargetVisible" :BoolValue false)))"""),

    F(AIC, "HandlePerception", """(fn HandlePerception (Actor Stimulus)
  (if (not (Class|BPHMCharacter|IsAlive :self @Bandit))
    (return))
  (bind (age expAge strength loc recv tag sensed) (Utilities|Struct|BreakAIStimulus Stimulus))
  (bind sense (AI|Perception|GetSenseClassforStimulus :Stimulus Stimulus))
  (if (Utilities|ClassIsChildOf :TestClass sense :ParentClass "/Script/AIModule.AISense_Sight")
    (CallFunction|HandleSight :Who Actor :Sensed sensed :Loc loc)
    (return))
  (if (Utilities|ClassIsChildOf :TestClass sense :ParentClass "/Script/AIModule.AISense_Damage")
    (CallFunction|HandleHit :Who Actor)
    (return))
  (if sensed
    (CallFunction|HandleNoise :Who Actor :Tag tag :Loc loc)))"""),

    F(AIC, "HandleSight", """(fn HandleSight (Who Sensed Loc)
  (bind ch (Utilities|Casting|CastToBP_HMCharacter :Object Who)
    (:then
      (if (Class|BPHMCharacter|IsEnemyOf :self @Bandit :Other ch)
        (bind cur (AI|Components|Blackboard|GetValueasObject :self @BBC :KeyName "TargetActor"))
        (bind vis (AI|Components|Blackboard|GetValueasBool :self @BBC :KeyName "TargetVisible"))
        (if Sensed
          (if (or (or (not vis) (== cur ch)) (== ch (Game|GetPlayerPawn :PlayerIndex 0)))
            (set! LastSeenTime (Utilities|Time|GetGameTimeinSeconds))
            (AI|Components|Blackboard|SetValueasObject :self @BBC :KeyName "TargetActor" :ObjectValue ch)
            (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "TargetVisible" :BoolValue true)
            (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "LastKnownLocation" :VectorValue Loc)
            (CallFunction|OnSeeEnemy :Dist (Math|Vector|Distance(Vector) (Transformation|GetActorLocation :self @Bandit) Loc) :Loc Loc))
          (else
            (if (== cur ch)
              (if (and (== @Alert 3) (CallFunction|PlayerInBush :P ch))
                (return))
              (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "TargetVisible" :BoolValue false)
              (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "LastKnownLocation" :VectorValue Loc))))))
    (:CastFailed)))"""),

    F(AIC, "OnSeeEnemy", """(fn OnSeeEnemy (Dist Loc)
  (if (or (== @Alert 3) (== @Alert 6))
    (return))
  (if (and (> Dist 1000.0) (or (== @Alert 0) (== @Alert 5)))
    (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "StimulusLocation" :VectorValue Loc)
    (CallFunction|SetAlert :NewState 1)
    (return))
  (if (and (== @Alert 1) (> Dist 600.0))
    (return))
  (CallFunction|SetAlert :NewState 3))"""),

    F(AIC, "HandleNoise", """(fn HandleNoise (Who Tag Loc)
  (if (or (== @Alert 3) (== @Alert 6))
    (return))
  (if (== Who @Bandit)
    (return))
  (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "StimulusLocation" :VectorValue Loc)
  (if (or (== Tag "Alert") (or (== @Alert 1) (or (== @Alert 2) (== @Alert 4))))
    (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "LastKnownLocation" :VectorValue Loc)
    (CallFunction|SetAlert :NewState 2)
    (return))
  (CallFunction|SetAlert :NewState 1))"""),

    F(AIC, "HandleHit", """(fn HandleHit (Who)
  (bind ch (Utilities|Casting|CastToBP_HMCharacter :Object Who)
    (:then
      (if (Class|BPHMCharacter|IsEnemyOf :self @Bandit :Other ch)
        (AI|Components|Blackboard|SetValueasObject :self @BBC :KeyName "TargetActor" :ObjectValue ch)
        (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "LastKnownLocation" :VectorValue (Transformation|GetActorLocation :self ch))
        (set! LastSeenTime (Utilities|Time|GetGameTimeinSeconds))
        (if (not (Class|BPHollowGameMode|HasToken :self @GM :Requester @Bandit))
          (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "NeedCover" :BoolValue true))
        (CallFunction|SetAlert :NewState 3)))
    (:CastFailed)))"""),

    F(AIC, "PlayerInBush", """(fn PlayerInBush (P)
  (if (!= P (Game|GetPlayerPawn :PlayerIndex 0))
    (return false))
  (bind bushes (Actor|GetAllActorsOfClass :ActorClass "/Game/Hollowmere/World/BP_HideBush.BP_HideBush_C"))
  (for hb bushes
    (if (Class|BPHideBush|HasPlayer :self hb)
      (return true)))
  (return false))"""),

    # close enough to the bush to find the player in it: straight into Combat (and the squad is called)
    F(AIC, "SpotInBush", """(fn SpotInBush (P)
  (AI|Components|Blackboard|SetValueasObject :self @BBC :KeyName "TargetActor" :ObjectValue P)
  (AI|Components|Blackboard|SetValueasBool :self @BBC :KeyName "TargetVisible" :BoolValue true)
  (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "LastKnownLocation" :VectorValue (Transformation|GetActorLocation :self P))
  (set! LastSeenTime (Utilities|Time|GetGameTimeinSeconds))
  (CallFunction|SetAlert :NewState 3))"""),

    # every other living bandit within AlertNoiseRange joins the fight against this bandit's target
    F(AIC, "AlertAllies", """(fn AlertAllies ()
  (bind t (Utilities|Casting|CastToActor :Object (AI|Components|Blackboard|GetValueasObject :self @BBC :KeyName "TargetActor"))
    (:then
      (bind here (Transformation|GetActorLocation :self @Bandit))
      (bind loc (Transformation|GetActorLocation :self t))
      (bind all (Actor|GetAllActorsOfClass :ActorClass "%s"))
      (for a all
        (if (!= a @Bandit)
          (if (Class|BPHMCharacter|IsAlive :self a)
            (if (< (Math|Vector|Distance(Vector) (Transformation|GetActorLocation :self a) here) T.AlertNoiseRange)
              (bind ac (Utilities|Casting|CastToAIC_Bandit :Object (Pawn|GetController :self a))
                (:then
                  (CallFunction|JoinFight :self ac :T t :Loc loc))
                (:CastFailed)))))))
    (:CastFailed)))""" % BANDIT_C),

    F(AIC, "JoinFight", """(fn JoinFight (T Loc)
  (if (or (== @Alert 3) (== @Alert 6))
    (return))
  (if (not (Class|BPHMCharacter|IsAlive :self @Bandit))
    (return))
  (AI|Components|Blackboard|SetValueasObject :self @BBC :KeyName "TargetActor" :ObjectValue T)
  (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "LastKnownLocation" :VectorValue Loc)
  (AI|Components|Blackboard|SetValueasVector :self @BBC :KeyName "StimulusLocation" :VectorValue Loc)
  (set! LastSeenTime (Utilities|Time|GetGameTimeinSeconds))
  (set! bJoining true)
  (CallFunction|SetAlert :NewState 3)
  (set! bJoining false))"""),

    EG(AIC, """(event EventOnPossess (PossessedPawn)
  (CallFunction|SetupBrain :P PossessedPawn))"""),
    aic_glue,
    CMP(AIC),
    aic_defaults,
    perception_config,
]


# ----------------------------------------------------------------------------- custom BT nodes
FINISH_FAIL = "(:CastFailed\n      (AI|BehaviorTree|FinishExecute :bSuccess false))"

NODE_JOBS = [
    EG(node("BTT_SetAlertState"), """(event AI|EventReceiveExecuteAI (OwnerController ControlledPawn)
  (bind c (Utilities|Casting|CastToAIC_Bandit :Object OwnerController)
    (:then
      (Class|AICBandit|SetAlert :self c :NewState @NewState)
      (if @ClearNeedCover
        (AI|Components|Blackboard|SetValueasBool :self (AI|GetBlackboard :Target OwnerController) :KeyName "NeedCover" :BoolValue false))
      (if @ClearRetreat
        (AI|Components|Blackboard|SetValueasBool :self (AI|GetBlackboard :Target OwnerController) :KeyName "WantsRetreat" :BoolValue false))
      (AI|BehaviorTree|FinishExecute :bSuccess true))
    %s))""" % FINISH_FAIL),

    EG(node("BTT_PickPatrolPoint"), """(event AI|EventReceiveExecuteAI (OwnerController ControlledPawn)
  (bind b (Utilities|Casting|CastToBP_Bandit :Object ControlledPawn)
    (:then
      (AI|Components|Blackboard|SetValueasVector :self (AI|GetBlackboard :Target OwnerController) :KeyName "PatrolLocation"
         :VectorValue (Class|BPBandit|NextPatrolPoint :self b))
      (AI|BehaviorTree|FinishExecute :bSuccess true))
    %s))""" % FINISH_FAIL),

    EG(node("BTT_MeleeAttack"), """(event AI|EventReceiveExecuteAI (OwnerController ControlledPawn)
  (bind b (Utilities|Casting|CastToBP_Bandit :Object ControlledPawn)
    (:then
      (bind t (Utilities|Casting|CastToBP_HMCharacter :Object (AI|Components|Blackboard|GetValueasObject
                :self (AI|GetBlackboard :Target OwnerController) :KeyName "TargetActor"))
        (:then
          (Class|BPBandit|MeleeSwing :self b :Target t)
          (Utilities|FlowControl|Delay :Duration T.BanditMeleeCooldown)
          (AI|BehaviorTree|FinishExecute :bSuccess true))
        %s))
    %s))""" % (FINISH_FAIL, FINISH_FAIL)),

    EG(node("BTT_ShootArrow"), """(event AI|EventReceiveExecuteAI (OwnerController ControlledPawn)
  (bind s (Utilities|Casting|CastToBP_HMCharacter :Object ControlledPawn)
    (:then
      (bind t (Utilities|Casting|CastToActor :Object (AI|Components|Blackboard|GetValueasObject
                :self (AI|GetBlackboard :Target OwnerController) :KeyName "TargetActor"))
        (:then
          (Class|BPHMCharacter|ShootAt :self s :Target t :Damage (select @UseRookDamage T.RookAttackDamage T.ArrowDamage)
             :Kind 1 :Speed T.ArrowSpeed :MissFirst @MissFirst)
          (AI|BehaviorTree|FinishExecute :bSuccess true))
        %s))
    %s))""" % (FINISH_FAIL, FINISH_FAIL)),

    EG(node("BTT_Bark"), """(event AI|EventReceiveExecuteAI (OwnerController ControlledPawn)
  (bind s (Utilities|Casting|CastToBP_HMCharacter :Object ControlledPawn)
    (:then
      (Class|BPHMCharacter|Say :self s :EventName @BarkName :Cooldown @Cooldown)
      (AI|BehaviorTree|FinishExecute :bSuccess true))
    (:CastFailed
      (AI|BehaviorTree|FinishExecute :bSuccess true))))"""),

    EG(node("BTT_ResolveSuspicion"), """(event AI|EventReceiveExecuteAI (OwnerController ControlledPawn)
  (bind c (Utilities|Casting|CastToAIC_Bandit :Object OwnerController)
    (:then
      (bind bbc (AI|GetBlackboard :Target OwnerController))
      (if (AI|Components|Blackboard|GetValueasBool :self bbc :KeyName "TargetVisible")
        (Class|AICBandit|SetAlert :self c :NewState 3)
        (AI|BehaviorTree|FinishExecute :bSuccess true)
        (return))
      ; it saw someone (TargetActor set): investigate where it LAST saw them (e.g. in a bush); a noise only:
      ; investigate the noise. The cast's branches end the chain, so both finish the task.
      (bind ta (Utilities|Casting|CastToActor :Object (AI|Components|Blackboard|GetValueasObject :self bbc :KeyName "TargetActor"))
        (:then
          (Class|AICBandit|SetAlert :self c :NewState 2)
          (AI|BehaviorTree|FinishExecute :bSuccess true))
        (:CastFailed
          (AI|Components|Blackboard|SetValueasVector :self bbc :KeyName "LastKnownLocation"
             :VectorValue (AI|Components|Blackboard|GetValueasVector :self bbc :KeyName "StimulusLocation"))
          (Class|AICBandit|SetAlert :self c :NewState 2)
          (AI|BehaviorTree|FinishExecute :bSuccess true))))
    %s))""" % FINISH_FAIL),

    O(node("BTD_HasAttackToken"), "PerformConditionCheckAI", """(fn PerformConditionCheckAI (OwnerController ControlledPawn)
  (bind g (Utilities|Casting|CastToBP_HollowGameMode :Object (Game|GetGameMode))
    (:then
      (bind got (Class|BPHollowGameMode|TryAcquireToken :self g :Requester ControlledPawn))
      (return got))
    (:CastFailed
      (return false))))"""),
    EG(node("BTD_HasAttackToken"), """(event AI|EventReceiveExecutionFinishAI (OwnerController ControlledPawn NodeResult)
  (bind g (Utilities|Casting|CastToBP_HollowGameMode :Object (Game|GetGameMode))
    (:then
      (Class|BPHollowGameMode|ReleaseToken :self g :Requester ControlledPawn))
    (:CastFailed)))"""),

    EG(node("BTS_BanditSenses"), """(event AI|EventReceiveTickAI (OwnerController ControlledPawn DeltaSeconds)
  (bind c (Utilities|Casting|CastToAIC_Bandit :Object OwnerController)
    (:then
      (CallFunction|Sense :C c))
    (:CastFailed)))"""),
    F(node("BTS_BanditSenses"), "AllyNear", """(fn AllyNear (B)
  (bind all (Actor|GetAllActorsOfClass :ActorClass "%s"))
  (for a all
    (if (!= a B)
      (if (Class|BPHMCharacter|IsAlive :self a)
        (if (< (Math|Vector|Distance(Vector) (Transformation|GetActorLocation :self a) (Transformation|GetActorLocation :self B))
               T.RetreatAllyRadius)
          (return true)))))
  (return false))""" % BANDIT_C),
    F(node("BTS_BanditSenses"), "CheckTarget", """(fn CheckTarget (C)
  (bind bbc (Class|AICBandit|GetBBC :self C))
  (bind tch (Utilities|Casting|CastToBP_HMCharacter :Object (AI|Components|Blackboard|GetValueasObject :self bbc :KeyName "TargetActor"))
    (:then
      (if (not (Class|BPHMCharacter|IsAlive :self tch))
        (AI|Components|Blackboard|ClearValue :self bbc :KeyName "TargetActor")
        (AI|Components|Blackboard|SetValueasBool :self bbc :KeyName "TargetVisible" :BoolValue false)
        (Class|AICBandit|SetAlert :self C :NewState 4)
        (return))
      (if (AI|Components|Blackboard|GetValueasBool :self bbc :KeyName "TargetVisible")
        ; perception only reports gaining/losing sight, so "last seen" has to be refreshed here while it lasts
        (Class|AICBandit|SetLastSeenTime :self C :LastSeenTime (Utilities|Time|GetGameTimeinSeconds))
        (AI|Components|Blackboard|SetValueasVector :self bbc :KeyName "LastKnownLocation" :VectorValue (Transformation|GetActorLocation :self tch))
        (else
          (if (Class|AICBandit|PlayerInBush :self C :P tch)
            (AI|Components|Blackboard|SetValueasBool :self bbc :KeyName "TargetVisible" :BoolValue true)
            (return))
          (if (> (- (Utilities|Time|GetGameTimeinSeconds) (Class|AICBandit|GetLastSeenTime :self C)) T.BanditMaxAge)
            (Class|AICBandit|SetAlert :self C :NewState 4)))))
    (:CastFailed
      (Class|AICBandit|SetAlert :self C :NewState 4))))"""),
    F(node("BTS_BanditSenses"), "Sense", """(fn Sense (C)
  (bind b (Class|AICBandit|GetBandit :self C))
  (if (not (Class|BPHMCharacter|IsAlive :self b))
    (return))
  (bind bbc (Class|AICBandit|GetBBC :self C))
  (bind alert (Class|AICBandit|GetAlert :self C))
  ; only a FIGHTING bandit retreats: checked in every state, a wounded bandit fled from a player it had
  ; never seen, walked home, patrolled, and fled again forever
  (if (and (== alert 3)
           (and (not (AI|Components|Blackboard|GetValueasBool :self bbc :KeyName "WantsRetreat"))
                (<= (Class|BPHMCharacter|HPRatio :self b) T.RetreatHealthPct)))
    (if (not (CallFunction|AllyNear :B b))
      (AI|Components|Blackboard|SetValueasBool :self bbc :KeyName "WantsRetreat" :BoolValue true)
      (Class|AICBandit|SetAlert :self C :NewState 6)
      (return)))
  (if (and (== alert 4) (> (Utilities|Time|GetGameTimeinSeconds) (Class|AICBandit|GetSearchEndTime :self C)))
    (Class|AICBandit|SetAlert :self C :NewState 5)
    (return))
  (if (and (!= alert 3) (!= alert 6))
    (bind pp (Game|GetPlayerPawn :PlayerIndex 0))
    (if (< (Math|Vector|Distance(Vector) (Transformation|GetActorLocation :self b) (Transformation|GetActorLocation :self pp))
           T.BanditBushDetectRange)
      (if (Class|AICBandit|PlayerInBush :self C :P pp)
        (Class|AICBandit|SpotInBush :self C :P pp)
        (return))))
  ; not yet sure (not in Combat): a player in a bush is not seen, even if this bandit glimpsed them going in.
  ; It goes to where it last saw them, in the bush (Suspicious -> Investigate), and finds them within
  ; BanditBushDetectRange. A bandit already in Combat keeps the player (CheckTarget).
  (if (and (!= alert 3) (!= alert 6))
    (if (AI|Components|Blackboard|GetValueasBool :self bbc :KeyName "TargetVisible")
      (bind pl (Game|GetPlayerPawn :PlayerIndex 0))
      (if (== (AI|Components|Blackboard|GetValueasObject :self bbc :KeyName "TargetActor") pl)
        (if (Class|AICBandit|PlayerInBush :self C :P pl)
          (AI|Components|Blackboard|SetValueasBool :self bbc :KeyName "TargetVisible" :BoolValue false)
          (AI|Components|Blackboard|SetValueasVector :self bbc :KeyName "LastKnownLocation" :VectorValue (Transformation|GetActorLocation :self pl))
          (return)))))
  (if (== alert 3)
    (CallFunction|CheckTarget :C C))
  ; sight events only fire when sight is GAINED or LOST: a bandit that already saw the player when an alarm
  ; sent it to investigate got no new event and walked on unaware next to it. Re-judge what it sees here.
  (if (and (AI|Components|Blackboard|GetValueasBool :self bbc :KeyName "TargetVisible")
           (or (== alert 2) (or (== alert 4) (== alert 5))))
    (bind seen (Utilities|Casting|CastToActor :Object (AI|Components|Blackboard|GetValueasObject :self bbc :KeyName "TargetActor"))
      (:then
        (bind loc (Transformation|GetActorLocation :self seen))
        (Class|AICBandit|OnSeeEnemy :self C :Dist (Math|Vector|Distance(Vector) (Transformation|GetActorLocation :self b) loc) :Loc loc))
      (:CastFailed))))"""),

    # Look at the target only while it is SEEN. SetFocus uses the Gameplay priority, which beats the
    # Move focus a MoveTo sets (a point ahead on the path); BTService_DefaultFocus uses the lowest
    # priority, so a repositioning archer turned its sight cone away and lost the player. Focusing an
    # unseen target would turn the bandit towards the player through walls, so the focus is cleared then.
    EG(node("BTS_FocusTarget"), """(event AI|EventReceiveTickAI (OwnerController ControlledPawn DeltaSeconds)
  (bind bbc (AI|GetBlackboard :Target OwnerController))
  (if (AI|Components|Blackboard|GetValueasBool :self bbc :KeyName "TargetVisible")
    (bind t (Utilities|Casting|CastToActor :Object (AI|Components|Blackboard|GetValueasObject :self bbc :KeyName "TargetActor"))
      (:then
        (AI|SetFocus :self OwnerController :NewFocus t))
      (:CastFailed
        (AI|ClearFocus :self OwnerController)))
    (else
      (AI|ClearFocus :self OwnerController))))
(event AI|EventReceiveDeactivationAI (OwnerController ControlledPawn)
  (AI|ClearFocus :self OwnerController))"""),
] + [CMP(node(n)) for n in NODES]


# ----------------------------------------------------------------------------- EQS
def ctx(name):
    if name == "Querier":
        return "/Script/CoreUObject.Class'/Script/AIModule.EnvQueryContext_Querier'"
    return "/Script/CoreUObject.Class'%s/%s.%s_C'" % (SH, name, name)


def tune(n):
    return float(unreal.load_asset(DA).get_editor_property(n))


DP_KEYS = ("BoolValue", "TraceFromContext", "PathFromContext", "SkipUnreachable")  # data-provider bools


def eqs_set(path, nodep, props):
    for k, v in props.items():
        if (isinstance(v, (int, float)) and not isinstance(v, bool)) or k in DP_KEYS:
            r = EQS.set_data_provider_value(path, nodep, k, str(v))
        else:
            r = EQS.set_property_value(path, nodep, k, str(v))
        if not getattr(r, "success", True):
            print("  !! eqs", path.rsplit("/", 1)[-1], nodep, k, v, getattr(r, "error", getattr(r, "error_message", r)))


def query(name, gen, gprops, tests):
    def job():
        path = BD + "/" + name
        if not exists(path):
            err = EQS.create_query(path)
            if err:
                print("  !! create", name, err)
        old = len(json.loads(EQS.get_query(path)).get("options", []))
        # the last option can't be removed, so insert the new one first, then drop the old ones behind it
        opt = EQS.add_option(path, gen, 0)
        # snap generated points onto the navmesh: unprojected donut points keep the querier's height, so on
        # sloped ground every point failed PathExist and the query returned nothing (archer near the tower)
        gp = dict(gprops, ProjectionData=NAV_PROJECTION)
        for _ in range(old):
            err = EQS.remove_option(path, "Option[1]")
            if err:
                print("  !! remove option", name, err)
        eqs_set(path, opt, gp)
        for cls, props in tests:
            tp = EQS.add_test(path, opt, cls)
            eqs_set(path, tp, props)
        EQS.compile_and_save(path)
        problems = EQS.validate_query(path)
        print("EQS", name, "->", "ok" if not problems else list(problems))
    return job


NAV_PROJECTION = "(TraceMode=Navigation,ProjectDown=1024.000000,ProjectUp=1024.000000,PostProjectionVerticalOffset=0.000000)"
PATH_OK = ("EnvQueryTest_Pathfinding", {"TestMode": "PathExist", "TestPurpose": "Filter", "FilterType": "Match",
                                        "BoolValue": "True"})
CLOSE_TO_ME = ("EnvQueryTest_Distance", {"TestPurpose": "Score", "ScoringEquation": "InverseLinear"})


def eqs_jobs():
    return [
        query("EQS_Cover", "EnvQueryGenerator_Donut",
              {"InnerRadius": 200.0, "OuterRadius": tune("BanditCoverRadius"), "NumberOfRings": 4, "PointsPerRing": 12},
              [("EnvQueryTest_Trace", {"Context": ctx("EQC_Target"), "TestPurpose": "Filter", "BoolValue": "True",
                                       "ItemHeightOffset": 80.0, "ContextHeightOffset": 60.0}),
               ("EnvQueryTest_Distance", {"DistanceTo": ctx("EQC_Target"), "TestPurpose": "Filter",
                                          "FilterType": "Minimum", "FloatValueMin": 300.0}),
               PATH_OK, CLOSE_TO_ME]),
        query("EQS_ArcherSpot", "EnvQueryGenerator_Donut",
              {"Center": ctx("EQC_Target"), "InnerRadius": tune("ArcherMin"), "OuterRadius": tune("ArcherMax"),
               "NumberOfRings": 3, "PointsPerRing": 16},
              # same line perception checks: from the archer's eyes (spot + ~150) to the target's centre
              [("EnvQueryTest_Trace", {"Context": ctx("EQC_Target"), "TestPurpose": "Filter", "BoolValue": "False",
                                       "ItemHeightOffset": 150.0, "ContextHeightOffset": 0.0}),
               PATH_OK, CLOSE_TO_ME]),
        query("EQS_Circle", "EnvQueryGenerator_Donut",
              {"Center": ctx("EQC_Target"), "InnerRadius": tune("BanditCircleMin"),
               "OuterRadius": tune("BanditCircleMax"), "NumberOfRings": 2, "PointsPerRing": 12},
              [PATH_OK, CLOSE_TO_ME]),
        query("EQS_SearchPoint", "EnvQueryGenerator_Donut",
              {"Center": ctx("EQC_LastKnown"), "InnerRadius": 150.0, "OuterRadius": tune("BanditSearchRadius"),
               "NumberOfRings": 3, "PointsPerRing": 10},
              [PATH_OK]),
        query("EQS_Flee", "EnvQueryGenerator_Donut",
              {"InnerRadius": tune("BanditFleeMin"), "OuterRadius": tune("BanditFleeMax"), "NumberOfRings": 3,
               "PointsPerRing": 12},
              [("EnvQueryTest_Distance", {"DistanceTo": ctx("EQC_Target"), "TestPurpose": "FilterAndScore",
                                          "FilterType": "Minimum", "FloatValueMin": tune("BanditFleeMin"),
                                          "ScoringEquation": "Linear"}),
               PATH_OK]),
    ]


# ----------------------------------------------------------------------------- behavior tree
class N:
    def __init__(self, cls, name="", props=None, keys=None, decos=(), svcs=(), kids=()):
        self.cls, self.name, self.props, self.keys = cls, name, props or {}, keys or {}
        self.decos, self.svcs, self.kids = decos, svcs, kids


def fv(v, key=""):
    return '(DefaultValue=%s,Key="%s")' % (v, key)


def bbd(key, op=None, value=None, abort="Both"):
    """Blackboard decorator. op: Set/NotSet for bool/object keys, an int for enum keys (== value)."""
    props = {"FlowAbortMode": abort, "NotifyObserver": "ResultChange"}
    if isinstance(op, int):
        # enum keys keep the entry NAME in StringValue; PreSave rebuilds IntValue from it (empty name -> 0)
        props.update({"ArithmeticOperation": "Equal", "StringValue": "NewEnumerator%d" % op, "IntValue": str(op)})
    elif op == "NotSet":
        # Writing BasicOperation=NotSet through the tool leaves the runtime OperationType at 0 ("Is Set"), so the
        # Chase branch ran while the target WAS visible (seen in the Gameplay Debugger). An inverted "Is Set" is
        # the same test and uses bInverseCondition, which the runtime reads directly.
        props.update({"BasicOperation": "Set", "bInverseCondition": "True"})
    else:
        props["BasicOperation"] = op or "Set"
    return ("BTDecorator_Blackboard", props, {"BlackboardKey": key})


def wait(t, dev=0.0, key=""):
    return N("BTTask_Wait", props={"WaitTime": fv(t, key), "RandomDeviation": fv(dev)})


def move(key, radius=80.0, rkey="", strafe=False):
    """strafe=True keeps the body turned to the focus (the target) while walking, so sight is not lost."""
    props = {"AcceptableRadius": fv(radius, rkey)}
    if strafe:
        props["bAllowStrafe"] = fv("True")  # FValueOrBBKey_Bool in 5.8, like AcceptableRadius
    return N("BTTask_MoveTo", props=props, keys={"BlackboardKey": key})


def face(key):
    return N("BTTask_RotateToFaceBBEntry", props={"Precision": fv(12.0)}, keys={"BlackboardKey": key})


def in_range(radius, inverse=False):
    """Decorator: the target is closer than radius. PathFindingBasedTest is switched off: HasReached also
    wants both feet on the same level, so an archer on its platform never counted as 'in range'."""
    props = {"AcceptableRadius": str(float(radius)), "bPathFindingBasedTest": fv("False")}
    if inverse:
        props["bInverseCondition"] = "True"
    return ("BTDecorator_IsAtLocation", props, {"BlackboardKey": "TargetActor"})


def eqs(name, mode="SingleResult"):
    q = "%s/%s.%s" % (BD, name, name)
    return N("BTTask_RunEQSQuery",
             props={"EQSRequest": "(QueryTemplate=\"/Script/AIModule.EnvQuery'%s'\",RunMode=%s)" % (q, mode)},
             keys={"BlackboardKey": "MoveLocation"})


def alert(state, clear=False, clear_retreat=False):
    p = {"NewState": str(state)}
    if clear:
        p["ClearNeedCover"] = "True"
    if clear_retreat:
        p["ClearRetreat"] = "True"
    return N("BTT_SetAlertState_C", props=p)


def tree():
    return N("BTComposite_Selector", "Brain",
             svcs=[("BTS_BanditSenses_C", {"Interval": "0.25", "RandomDeviation": "0.05"}, {})],
             kids=[
                 # flee once, catch breath, then head home (Return). Meeting the player alone again on
                 # the way starts a new retreat; meeting it near allies means fighting on.
                 N("BTComposite_Sequence", "Retreat", decos=[bbd("WantsRetreat", "Set")],
                   kids=[alert(6), eqs("EQS_Flee"), move("MoveLocation", 100.0), wait(4.0, 1.0),
                         alert(5, clear_retreat=True)]),
                 N("BTComposite_Selector", "Combat",
                   decos=[bbd("AlertState", 3), bbd("TargetActor", "Set", abort="Self")],
                   # keep looking at the target while it is seen, also while walking (sight cone stays on it)
                   svcs=[("BTS_FocusTarget_C", {"Interval": "0.15", "RandomDeviation": "0.0"}, {})],
                   kids=[
                       # Archer: shoot while it sees the target from a good range, otherwise walk to a spot that
                       # has one. TargetVisible is checked per branch: the walk itself does not watch it (abort
                       # None), so passing behind a wall on the way does not cancel the move and start a chase.
                       N("BTComposite_Selector", "Archer", decos=[bbd("IsArcher", "Set", abort="None")],
                         kids=[
                             # in range and not crowded: keep the spot (the tower's high ground) and shoot
                             N("BTComposite_Sequence", "HoldAndShoot",
                               decos=[bbd("TargetVisible", "Set", abort="Self"), in_range(tune("ArcherMax")),
                                      in_range(tune("ArcherMin") * 0.5, inverse=True)],
                               kids=[face("TargetActor"), N("BTT_ShootArrow_C"),
                                     wait(2.0, 0.0, "ArcherFireInterval")]),
                             # too close or too far: walk to a spot ArcherMin..ArcherMax away with a clear line,
                             # then the tree starts over and HoldAndShoot checks the sight line again
                             N("BTComposite_Sequence", "Reposition", decos=[bbd("TargetVisible", "Set", abort="None")],
                               kids=[eqs("EQS_ArcherSpot"), move("MoveLocation", 120.0, strafe=True), wait(0.3)]),
                             # no spot found or the walk failed: shoot from here
                             N("BTComposite_Sequence", "ShootHere", decos=[bbd("TargetVisible", "Set", abort="Self")],
                               kids=[face("TargetActor"), N("BTT_ShootArrow_C"),
                                     wait(2.0, 0.0, "ArcherFireInterval")]),
                         ]),
                       # hit without an attack token: hide from the attacker first (also from one it cannot see)
                       N("BTComposite_Sequence", "TakeCover", decos=[bbd("NeedCover", "Set")],
                         kids=[eqs("EQS_Cover"), move("MoveLocation", 80.0), wait(3.0, 0.0, "CoverHoldTime"),
                               alert(3, clear=True)]),
                       # lost sight: walk to where it was last seen
                       N("BTComposite_Sequence", "Chase", decos=[bbd("TargetVisible", "NotSet")],
                         kids=[move("LastKnownLocation", 100.0), wait(0.5)]),
                       # archers never walk into melee (they back off and shoot instead)
                       N("BTComposite_Sequence", "Melee",
                         decos=[bbd("IsArcher", "NotSet", abort="None"), ("BTD_HasAttackToken_C", {}, {})],
                         kids=[move("TargetActor", 120.0, "MeleeAcceptRadius"), face("TargetActor"),
                               N("BTT_MeleeAttack_C")]),
                       N("BTComposite_Sequence", "Circle",
                         kids=[eqs("EQS_Circle"), move("MoveLocation", 80.0, strafe=True), face("TargetActor"),
                               wait(1.0, 0.5)]),
                   ]),
                 N("BTComposite_Sequence", "Suspicious", decos=[bbd("AlertState", 1)],
                   kids=[face("StimulusLocation"), wait(2.0, 0.0, "SuspiciousTime"), N("BTT_ResolveSuspicion_C")]),
                 N("BTComposite_Sequence", "Investigate", decos=[bbd("AlertState", 2)],
                   kids=[move("LastKnownLocation", 100.0), wait(1.5), alert(4)]),
                 N("BTComposite_Sequence", "Search", decos=[bbd("AlertState", 4)],
                   kids=[eqs("EQS_SearchPoint", "RandomBest25Pct"), move("MoveLocation", 100.0),
                         N("BTT_Bark_C", props={"BarkName": "Bark.Bandit.Search", "Cooldown": "9.0"}),
                         wait(1.5, 0.5)]),
                 N("BTComposite_Sequence", "Return", decos=[bbd("AlertState", 5)],
                   kids=[move("HomeLocation", 120.0), alert(0)]),
                 N("BTComposite_Sequence", "Patrol", decos=[bbd("AlertState", 0, abort="Self")],
                   kids=[N("BTT_PickPatrolPoint_C"), move("PatrolLocation", 80.0), wait(3.0, 1.0)]),
                 wait(0.5),
             ])


ERRORS = []


def _chk(what, r):
    s = r if isinstance(r, str) else ""
    ok = getattr(r, "success", None)
    if (s and s.startswith("ERROR")) or ok is False:
        ERRORS.append("%s -> %s" % (what, getattr(r, "error", getattr(r, "error_message", r))))
    return r


def _sub(path, cls, props, keys):
    for k, v in keys.items():
        _chk("%s.%s" % (path, k), BTS.set_node_blackboard_key(BT, path, k, v))
    for k, v in props.items():
        _chk("%s.%s" % (path, k), BTS.set_node_property_value(BT, path, k, v))


def build_node(parent, n):
    path = _chk("add " + n.cls, BTS.add_node(BT, parent, n.cls))
    if not path or path.startswith("ERROR"):
        return
    _sub(path, n.cls, n.props, n.keys)
    for cls, props, keys in n.decos:
        d = _chk("deco " + cls, BTS.add_decorator(BT, path, cls))
        if d and not d.startswith("ERROR"):
            _sub(d, cls, props, keys)
    for cls, props, keys in n.svcs:
        s = _chk("svc " + cls, BTS.add_service(BT, path, cls))
        if s and not s.startswith("ERROR"):
            _sub(s, cls, props, keys)
    for k in n.kids:
        build_node(path, k)
    if n.name:
        err = BTS.set_node_name(BT, path, n.name)
        if err:
            ERRORS.append("name %s -> %s" % (n.name, err))


def bt_create():
    """Empty the tree IN PLACE. Deleting and re-creating the asset nulls the RunBehaviorTree pin in
    AIC_Bandit (the editor clears references to a deleted asset), so the controller would run nothing."""
    if not exists(BT):
        err = BTS.create_behavior_tree(BT, BB)
        print("BT created:", err or "ok")
        return
    del ERRORS[:]
    t = json.loads(BTS.get_tree(BT))
    if t.get("children"):
        top = t["children"][0]
        for c in reversed(top.get("children", [])):
            err = BTS.remove_node(BT, c["path"])
            if err:
                ERRORS.append("remove %s -> %s" % (c["path"], err))
        for sub in reversed(top.get("services", []) + top.get("decorators", [])):
            err = BTS.remove_sub_node(BT, sub["path"])
            if err:
                ERRORS.append("remove %s -> %s" % (sub["path"], err))
    print("BT emptied in place:", "ok" if not ERRORS else ERRORS)


def bt_branch(i):
    """Top selector + its services on i == -1, else build one child of the top selector."""
    def job():
        del ERRORS[:]
        t = tree()
        if i < 0:
            kids = json.loads(BTS.get_tree(BT)).get("children", [])
            path = kids[0]["path"] if kids else _chk("add top", BTS.add_node(BT, "Root", t.cls))
            for cls, props, keys in t.svcs:
                s = _chk("svc " + cls, BTS.add_service(BT, path, cls))
                if s and not s.startswith("ERROR"):
                    _sub(s, cls, props, keys)
        else:
            top = json.loads(BTS.get_tree(BT))["children"][0]["path"]
            build_node(top, t.kids[i])
        print("BT branch", i, "->", "ok" if not ERRORS else ERRORS)
    return job


def bt_finish():
    top = json.loads(BTS.get_tree(BT))["children"][0]["path"]
    err = BTS.set_node_name(BT, top, "Brain")
    print("rename top:", err or "ok")
    print("compile:", BTS.compile_and_save(BT) or "ok")
    print("validate:", list(BTS.validate_tree(BT)) or "clean")


def bt_jobs():
    return [bt_create, bt_branch(-1)] + [bt_branch(i) for i in range(len(tree().kids))] + [bt_finish]


# ----------------------------------------------------------------------------- placement
def place():
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actors = eas.get_all_level_actors()
    for a in actors:
        if str(a.get_folder_path()).startswith("AI/Bandits"):
            eas.destroy_actor(a)
    spots = {a.get_actor_label(): a for a in actors if isinstance(a, unreal.TargetPoint)}
    camp = sorted(n for n in spots if n.startswith("Spot_Camp_Patrol_"))
    road_a = sorted(n for n in spots if n.startswith("Spot_PatrolA_"))
    road_b = sorted(n for n in spots if n.startswith("Spot_PatrolB_"))
    print("spots camp/A/B:", len(camp), len(road_a), len(road_b))

    def spawn(cls_path, label, at, points):
        cls = hmlib.resolve_class(cls_path)
        sp = spots[at]
        a = eas.spawn_actor_from_class(cls, sp.get_actor_location() + unreal.Vector(0, 0, 10), sp.get_actor_rotation())
        a.set_actor_label(label)
        a.set_folder_path("AI/Bandits")
        a.set_editor_property("PatrolPoints", [spots[p] for p in points])
        return a

    for i in range(4):
        order = camp[i:] + camp[:i]
        spawn(BANDIT_C, "Bandit_Camp_%d" % (i + 1), order[0], order)
    spawn(ARCHER_C, "Bandit_Archer", "Spot_Camp_ArcherHome", ["Spot_Camp_ArcherHome"])
    spawn(BANDIT_C, "Bandit_RoadA", road_a[0], road_a)
    spawn(BANDIT_C, "Bandit_RoadB", road_b[0], road_b)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    print("bandits placed:", len([a for a in eas.get_all_level_actors()
                                  if str(a.get_folder_path()).startswith("AI/Bandits")]))


STEPS = {"assets": [make_assets, make_bb], "sigs": SIGS, "ctx": CTX_JOBS, "pawn": PAWN_JOBS, "aic": AIC_JOBS,
         "nodes": NODE_JOBS, "eqs": eqs_jobs(), "bt": bt_jobs(), "place": [place], "defaults": [bandit_defaults],
         "perception": [perception_config]}

hmlib.run_steps(STEPS, list(globals().get("HM_STEPS") or []))
