"""Layer 3b - shared character base, barker, player, projectile, game mode, HUD, time skip.
Steps (run with the resumable driver): sigs barker char player glue proj gm hudlayout hud tod
Every step is a list of small jobs so one editor call stays inside the 30 s Python limit.
Graphs are written with the engine graph DSL (dsl.py). Idempotent: each job wipes what it rewrites."""
import importlib
import sys

AGENT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)
import unreal  # noqa: E402
import hmlib  # noqa: E402
import dsl  # noqa: E402
importlib.reload(hmlib)
importlib.reload(dsl)

BS = unreal.BlueprintService
CH = "/Game/Hollowmere/Characters"
CORE = "/Game/Hollowmere/Core"
UI = "/Game/Hollowmere/UI"
ANIM = "/Game/Hollowmere/Anim"
MAT = "/Game/Hollowmere/Materials"
DA = "/Game/Hollowmere/Data/DA_AITuning.DA_AITuning"
DT_BARKS = "/Game/Hollowmere/Data/DT_Barks.DT_Barks"
DT_ITEMS = "/Game/Hollowmere/Data/DT_Items.DT_Items"

BARKER = CORE + "/BPC_Barker"
BASE = CH + "/BP_HMCharacter"
PLAYER = CH + "/BP_Player"
PROJ = CORE + "/BP_Projectile"
GM = CORE + "/BP_HollowGameMode"
HUD = UI + "/WBP_HUD"
TOD = CORE + "/BP_TimeOfDay"
CHAR_C = BASE + ".BP_HMCharacter_C"
PLAYER_C = PLAYER + ".BP_Player_C"
INPUT_DIR = "/Game/Hollowmere/Input"
PROJ_C = PROJ + ".BP_Projectile_C"
TOD_C = TOD + ".BP_TimeOfDay_C"


def write(bp, graph_name, code):
    err = dsl.write(bp, graph_name, code)
    print("DSL", bp.rsplit("/", 1)[-1], graph_name, "->", "ok" if err is None else err)
    return err is None


def fn(bp, name, ins=(), outs=(), code=None):
    """(re)create a function: signature then DSL body (the body graph is wiped first)."""
    hmlib.func(bp, name, ins, outs, strict=bool(ins or outs))
    if code is not None:
        hmlib.wipe(bp, name)
        write(bp, name, code)


def F(bp, name, code, ins=(), outs=()):
    """Job: write one function body."""
    return lambda: fn(bp, name, ins, outs, code)


def O(bp, name, code):
    """Job: override a parent function (hook) and write its body."""
    def job():
        if not BS.function_exists(bp, name) or not [g for g in dsl.graphs(bp) if g.endswith(":" + name)]:
            BS.override_function(bp, name)
        hmlib.wipe(bp, name)
        write(bp, name, code)
    return job


def EG(bp, code):
    """Job: wipe and rewrite the EventGraph."""
    def job():
        hmlib.wipe(bp, "EventGraph", keep=())
        write(bp, "EventGraph", code)
    return job


def CMP(bp, quiet=False):
    return lambda: hmlib.compile_bp(bp, quiet=quiet)


# ----------------------------------------------------------------------------- signatures
def sig_barker():
    for n, t, d in (("SpeakerId", "name", "Villager"), ("DisplayName", "text", ""), ("SpeakerColor", "FLinearColor", ""),
                    ("GlobalCooldown", "float", "0.0"), ("LastBarkTime", "float", "-100.0")):
        hmlib.var(BARKER, n, t, d)
    hmlib.var(BARKER, "CdNames", "name", array=True)
    hmlib.var(BARKER, "CdTimes", "float", array=True)
    hmlib.var(BARKER, "Cands", "name", array=True)
    hmlib.var(BARKER, "Tuning", "PDA_AITuning_C", DA)
    hmlib.func(BARKER, "Setup", [("Speaker", "name"), ("Display", "text"), ("Color", "FLinearColor"), ("Cooldown", "float")], strict=True)
    hmlib.func(BARKER, "PickLine", [("EventName", "name")], [("Line", "text"), ("Found", "bool")], strict=True)
    hmlib.func(BARKER, "Bark", [("Event", "FGameplayTag"), ("Cooldown", "float")], [("Said", "bool")], strict=True)
    hmlib.func(BARKER, "BarkName", [("EventName", "name"), ("Cooldown", "float")], [("Said", "bool")], strict=True)
    hmlib.compile_bp(BARKER, quiet=True)


def sig_hud_vars():
    hmlib.var(HUD, "Tuning", "PDA_AITuning_C", DA)
    hmlib.var(HUD, "TimeActor", "BP_TimeOfDay_C")
    for n in ("QName", "QLine"):
        hmlib.var(HUD, n, "text", array=True)
    hmlib.var(HUD, "QColor", "FLinearColor", array=True)
    hmlib.var(HUD, "QOp", "float", array=True)
    for n in ("T0", "T1", "ToastT", "NoteT", "S0O", "S1O", "BlurT"):
        hmlib.var(HUD, n, "float", "0.0")
    for n in ("S0N", "S0L", "S1N", "S1L"):
        hmlib.var(HUD, n, "text", "")
    for n in ("S0C", "S1C"):
        hmlib.var(HUD, n, "FLinearColor", "")
    hmlib.compile_bp(HUD, quiet=True)


BASE_FUNCS = (("OnSetup", (), ()), ("OnTick", (("Dt", "float"),), ()),
              ("HandleDamage", (("Damage", "float"), ("Causer", "Actor")), ()),
              ("OnModifyDamage", (("Damage", "float"), ("Causer", "Actor")), (("Result", "float"),)),
              ("OnHurt", (("Damage", "float"), ("Causer", "Actor")), ()),
              ("Die", (("Killer", "Actor"),), ()), ("OnDeath", (("Killer", "Actor"),), ()),
              ("Ragdoll", (), ()),
              ("Say", (("EventName", "name"), ("Cooldown", "float")), (("Said", "bool"),)),
              ("SetAIState", (("Tag", "FGameplayTag"),), ()),
              ("IsEnemyOf", (("Other", "Actor"),), (("Enemy", "bool"),)),
              ("IsAlive", (), (("Alive", "bool"),)), ("TeamId", (), (("Team", "int"),)),
              ("ApplyTint", (), ()), ("SetRunning", (("Run", "bool"),), ()),
              ("ReceiveCommand", (("Cmd", "int"),), ()), ("OnDealtDamage", (("Target", "Actor"),), ()),
              ("HealBy", (("Amount", "float"),), ()), ("EmitNoise", (("Tag", "name"), ("Range", "float")), ()),
              ("HPRatio", (), (("Ratio", "float"),)), ("SetSpeedScale", (("Scale", "float"),), ()),
              ("ShowHPBar", (("Seconds", "float"),), ()), ("UpdateHPBar", (), ()), ("CheckSeesPlayer", (), ()), ("SetupHPBar", (), ()),
              ("SetupNameTag", (), ()), ("UpdateNameTag", (), ()), ("BossStatus", (), (("S", "string"),)))


def sig_base():
    for n, t, d in (("HP", "float", "100.0"), ("MaxHP", "float", "100.0"), ("bDead", "bool", "false"),
                    ("Team", "int", "2"), ("WalkSpeed", "float", "200.0"), ("RunSpeed", "float", "450.0"),
                    ("HomeLocation", "FVector", ""), ("bRunning", "bool", "false"), ("SpeedScale", "float", "1.0"),
                    ("HPBarUntil", "float", "0.0"), ("NextHPCheck", "float", "0.0"),
                    ("bShowNameTag", "bool", "true"), ("NextNameCheck", "float", "0.0")):
        hmlib.var(BASE, n, t, d)
    hmlib.var(BASE, "DisplayName", "text", "", editable=True, category="Default")
    hmlib.var(BASE, "SpeakerId", "name", "Villager", editable=True, category="Default")
    hmlib.var(BASE, "BodyColor", "FLinearColor", "(R=0.6,G=0.55,B=0.45,A=1.0)", editable=True, category="Default")
    hmlib.var(BASE, "AIStateTag", "FGameplayTag", "", category="Default")
    hmlib.var(BASE, "Tuning", "PDA_AITuning_C", DA)
    hmlib.comp(BASE, "BPC_Barker_C", "Barker")
    hmlib.comp(BASE, "NavigationInvokerComponent", "Invoker")
    # health bar over enemies (Team 1), shown while they see the player and for a while after a hit
    hmlib.comp(BASE, "WidgetComponent", "HPBarWidget")
    # name tag over every NPC (the player turns it off), shown within NameTagRange
    hmlib.comp(BASE, "WidgetComponent", "NameWidget")
    for f, ins, outs in BASE_FUNCS:
        hmlib.func(BASE, f, ins, outs, strict=True)
    hmlib.compile_bp(BASE, quiet=True)


PLAYER_FUNCS = (("InMove", (("Value", "FVector2D"),), ()), ("InLook", (("Value", "FVector2D"),), ()),
                ("InJump", (), ()), ("InSprint", (("On", "bool"),), ()), ("InAttack", (), ()),
                ("InBolt", (), ()), ("ReleaseBolt", (), ()), ("InInteract", (), ()), ("InCmd", (("Cmd", "int"),), ()),
                ("InTimeSkip", (), ()), ("InUI", (("Code", "int"),), ()),
                ("ShowSubtitle", (("Speaker", "text"), ("Color", "FLinearColor"), ("Line", "text"),
                                  ("Opacity", "float")), ()),
                ("Toast", (("Msg", "text"), ("Seconds", "float")), ()), ("Note", (("Msg", "text"), ("Seconds", "float")), ()),
                ("Respawn", (), ()), ("AddGold", (("Amount", "int"),), ()), ("Blur", (("Seconds", "float"),), ()))


def sig_player():
    hmlib.comp(PLAYER, "SpringArmComponent", "CameraBoom")
    hmlib.comp(PLAYER, "CameraComponent", "FollowCamera", "CameraBoom")
    for n, t, d in (("Gold", "int", "120"), ("RookCmd", "int", "0"), ("NextAttack", "float", "0.0"),
                    ("NextBolt", "float", "0.0"), ("bShopOpen", "bool", "false"), ("PromptMsg", "text", ""),
                    ("AimRot", "FRotator", ""), ("OffRoadTime", "float", "0.0")):
        hmlib.var(PLAYER, n, t, d)
    hmlib.var(PLAYER, "HUD", "WBP_HUD_C")
    hmlib.var(PLAYER, "CurrentTarget", "Actor")
    hmlib.var(PLAYER, "TimeActor", "BP_TimeOfDay_C")
    hmlib.var(PLAYER, "Rook", "BP_HMCharacter_C")
    hmlib.var(PLAYER, "ItemCounts", "int", "", array=True)
    for f, ins, outs in PLAYER_FUNCS:
        hmlib.func(PLAYER, f, ins, outs, strict=True)
    hmlib.compile_bp(PLAYER, quiet=True)


HUD_FUNCS = (("Init", (("P", "BP_Player_C"),)),
             ("PushSubtitle", (("Speaker", "text"), ("Color", "FLinearColor"), ("Line", "text"), ("Opacity", "float"))),
             ("ShowToast", (("Msg", "text"), ("Seconds", "float"))), ("ShowNote", (("Msg", "text"), ("Seconds", "float"))),
             ("SetBoss", (("B", "BP_HMCharacter_C"),)),
             ("ShowSlot", (("Index", "int"), ("Speaker", "text"), ("Line", "text"), ("Color", "FLinearColor"),
                           ("Opacity", "float"), ("Time", "float"))),
             ("PopInto", (("Index", "int"),)), ("UpdateSubs", (("Dt", "float"),)),
             ("RefreshPlayer", ()), ("RefreshBoss", ()), ("ShowBlur", (("Seconds", "float"),)), ("PlaceMarks", ()))


def sig_hud_funcs():
    hmlib.var(HUD, "Player", "BP_Player_C")
    hmlib.var(HUD, "Boss", "BP_HMCharacter_C")
    for f, ins in HUD_FUNCS:
        hmlib.func(HUD, f, ins, strict=True)
    hmlib.compile_bp(HUD, quiet=True)


def sig_misc():
    for n, t, d in (("Damage", "float", "10.0"), ("Team", "int", "0"), ("Kind", "int", "0"),
                    ("Speed", "float", "2500.0"), ("Gravity", "float", "0.0")):
        hmlib.var(PROJ, n, t, d, editable=True, expose=True)
    hmlib.var(PROJ, "bSpent", "bool", "false")
    hmlib.func(PROJ, "Launch", [("Dmg", "float"), ("TeamIn", "int"), ("KindIn", "int"), ("SpeedIn", "float"),
                                ("GravityIn", "float")], strict=True)
    hmlib.var(GM, "Tokens", "Actor", array=True)
    hmlib.var(GM, "Keep", "Actor", array=True)
    hmlib.var(GM, "Tuning", "PDA_AITuning_C", DA)
    hmlib.func(GM, "TryAcquireToken", [("Requester", "Actor")], [("Granted", "bool")], strict=True)
    hmlib.func(GM, "ReleaseToken", [("Requester", "Actor")], strict=True)
    hmlib.func(GM, "HasToken", [("Requester", "Actor")], [("Has", "bool")], strict=True)
    hmlib.func(GM, "CleanTokens", strict=True)
    hmlib.func(TOD, "SkipHours", [("H", "float")], strict=True)
    for p in (PROJ, GM, TOD):
        hmlib.compile_bp(p, quiet=True)


def enemy_hp_widget():
    """WBP_EnemyHP: one progress bar; BP_HMCharacter's HPBarWidget shows it over enemies (screen space)."""
    w = UI + "/WBP_EnemyHP"
    hmlib.create_bp(w, "", kind="widget")
    WS = unreal.WidgetService
    if not WS.widget_exists(w, "Bar"):
        r = WS.add_component(w, "ProgressBar", "Bar", "")
        if not r.success:
            print("  !! add Bar", r.error_message)
    for k, v in (("Percent", "1.0"), ("FillColorAndOpacity", "(R=0.85,G=0.1,B=0.08,A=1)")):
        if not WS.set_property(w, "Bar", k, v):
            print("  !! set Bar", k, v)
    hmlib.func(w, "SetRatio", [("R", "float")], strict=True)
    hmlib.compile_bp(w, quiet=True)
    hmlib.wipe(w, "SetRatio")
    write(w, "SetRatio", """(fn SetRatio (R)
  (Progress|SetPercent :self @WBP_EnemyHP:Bar :InPercent R))""")
    hmlib.compile_bp(w)


def name_tag_widget():
    """WBP_NameTag: one centred text with a shadow; BP_HMCharacter's NameWidget shows it over NPCs."""
    w = UI + "/WBP_NameTag"
    hmlib.create_bp(w, "", kind="widget")
    WS = unreal.WidgetService
    if not WS.widget_exists(w, "NameText"):
        r = WS.add_component(w, "TextBlock", "NameText", "")
        if not r.success:
            print("  !! add NameText", r.error_message)
    for k, v in (("Font", FONT.format(face="Bold", size=13)), ("Justification", "Center"),
                 ("ShadowOffset", "(X=1.2,Y=1.2)"), ("ShadowColorAndOpacity", "(R=0,G=0,B=0,A=0.9)"),
                 ("Text", "Name")):
        if not WS.set_property(w, "NameText", k, v):
            print("  !! set NameText", k, v)
    hmlib.func(w, "SetName", [("Name", "text"), ("Color", "FLinearColor")], strict=True)
    hmlib.compile_bp(w, quiet=True)
    hmlib.wipe(w, "SetName")
    write(w, "SetName", """(fn SetName (Name Color)
  (Widget|SetText(Text) :self @WBP_NameTag:NameText :InText Name)
  (Class|Text|SetColorandOpacity :self @WBP_NameTag:NameText :ColorAndOpacity (Utilities|Struct|MakeSlateColor :SpecifiedColor Color)))""")
    hmlib.compile_bp(w)


SIGS = [enemy_hp_widget, name_tag_widget, sig_barker, sig_hud_vars, sig_base, sig_player, sig_hud_funcs, sig_misc]


# ----------------------------------------------------------------------------- barker
BARKER_JOBS = [
    F(BARKER, "Setup", """(fn Setup (Speaker Display Color Cooldown)
  (set! SpeakerId Speaker)
  (set! DisplayName Display)
  (set! SpeakerColor (Math|Color|Lerp(LinearColor) :A Color :B (Utilities|Struct|MakeLinearColor :R 1.0 :G 1.0 :B 1.0 :A 1.0) :Alpha 0.4))
  (set! GlobalCooldown Cooldown))"""),

    F(BARKER, "PickLine", """(fn PickLine (EventName)
  (Utilities|Array|Clear @Cands)
  (bind names (DataTable|GetDataTableRowNames :Table "%s"))
  (for rn names
    (bind row (Utilities|GetDataTableRow :DataTable "%s" :RowName rn)
      (:then
        (bind (spk ev txt) (Utilities|Struct|BreakFBark row))
        (if (and (== spk @SpeakerId) (== (GameplayTags|GetTagName ev) EventName))
          (Utilities|Array|Add @Cands rn)))
      (:RowNotFound)))
  (bind n (Utilities|Array|Length @Cands))
  (if (== n 0)
    (return "" false))
  (bind pick (Utilities|Array|Get(acopy) @Cands (Math|Random|RandomIntegerinRange 0 (- n 1))))
  (bind row2 (Utilities|GetDataTableRow :DataTable "%s" :RowName pick)
    (:then
      (bind (spk2 ev2 txt2) (Utilities|Struct|BreakFBark row2))
      (return txt2 true))
    (:RowNotFound
      (return "" false))))""" % (DT_BARKS, DT_BARKS, DT_BARKS),
      ins=[("EventName", "name")], outs=[("Line", "text"), ("Found", "bool")]),

    F(BARKER, "Bark", """(fn Bark (Event Cooldown)
  (bind said (CallFunction|BarkName :EventName (GameplayTags|GetTagName Event) :Cooldown Cooldown))
  (return said))"""),

    F(BARKER, "BarkName", """(fn BarkName (EventName Cooldown)
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (if (< (- now @LastBarkTime) @GlobalCooldown)
    (return false))
  (bind idx (Utilities|Array|FindItem @CdNames EventName))
  (if (>= idx 0)
    (if (< (- now (Utilities|Array|Get(acopy) @CdTimes idx)) Cooldown)
      (return false)))
  (bind (line found) (CallFunction|PickLine :EventName EventName))
  (if (not found)
    (return false))
  (if (>= idx 0)
    (Utilities|Array|SetArrayElem @CdTimes idx now)
    (else
      (Utilities|Array|Add @CdNames EventName)
      (Utilities|Array|Add @CdTimes now)))
  (set! LastBarkTime now)
  (bind player (Game|GetPlayerCharacter :PlayerIndex 0))
  (bind d (Transformation|GetDistanceTo :self (Components|GetOwner) :OtherActor player))
  (if (> d T.SubRange)
    (return false))
  (bind k (Math|Float|Clamp(Float) (/ (- d T.SubFullOpacityRange) (- T.SubRange T.SubFullOpacityRange)) 0.0 1.0))
  (bind op (Math|Float|Lerp 1.0 T.SubMinOpacity k))
  (bind pl (Utilities|Casting|CastToBP_Player :Object player)
    (:then
      (Class|BPPlayer|ShowSubtitle :self pl :Speaker @DisplayName :Color @SpeakerColor :Line line :Opacity op)
      (return true))
    (:CastFailed
      (return false))))"""),
    lambda: unreal.BlueprintEditorLibrary.remove_unused_variables(hmlib.load(BARKER)),
    CMP(BARKER),
]


# ----------------------------------------------------------------------------- base character
def char_defaults():
    bp = BASE
    hmlib.cdo_comp(bp, "mesh",
                   skeletal_mesh_asset=hmlib.load("/MoverExamples/Characters/Mannequins/Meshes/SKM_Manny_Simple"),
                   anim_class=hmlib.resolve_class(ANIM + "/ABP_Hollow.ABP_Hollow_C"),
                   relative_location=unreal.Vector(0, 0, -90), relative_rotation=unreal.Rotator(0, 0, -90))
    hmlib.cdo_comp(bp, "character_movement", orient_rotation_to_movement=False,
                   use_controller_desired_rotation=True, rotation_rate=unreal.Rotator(0, 0, 540))
    # readable faction colours: Manny paint made non-metallic, both slots use the tint instance,
    # ApplyTint then sets "Tint" from BodyColor at BeginPlay
    for n in ("MI_Char_Player", "MI_Char_Rook", "MI_Char_Bandit", "MI_Char_Warden", "MI_Char_Villager"):
        m = hmlib.load("/Game/Hollowmere/Materials/" + n)
        unreal.MaterialEditingLibrary.set_material_instance_scalar_parameter_value(m, "MetalPaintMetallic", 0.0)
        unreal.MaterialEditingLibrary.update_material_instance(m)
        hmlib.save("/Game/Hollowmere/Materials/" + n)
    sk = hmlib.load("/MoverExamples/Characters/Mannequins/Meshes/SKM_Manny_Simple")
    mi = hmlib.load("/Game/Hollowmere/Materials/MI_Char_Villager")
    hmlib.cdo_comp(bp, "mesh", override_materials=[mi] * len(sk.get_editor_property("materials")))
    hmlib.cprop(bp, "HPBarWidget", "WidgetClass", UI + "/WBP_EnemyHP.WBP_EnemyHP_C")
    hmlib.cprop(bp, "HPBarWidget", "Space", "Screen")
    hmlib.cprop(bp, "HPBarWidget", "DrawSize", "(X=110,Y=12)")
    hmlib.cprop(bp, "HPBarWidget", "RelativeLocation", "(X=0,Y=0,Z=118)")
    hmlib.collision(bp, "HPBarWidget", "NoCollision")
    hmlib.cprop(bp, "Invoker", "TileGenerationRadius", "3000.0")
    hmlib.cprop(bp, "Invoker", "TileRemovalRadius", "5000.0")
    hmlib.set_cdo(bp, "bUseControllerRotationYaw", "False")
    hmlib.set_cdo(bp, "AutoPossessAI", "PlacedInWorldOrSpawned")


CHAR_JOBS = [
    char_defaults,
    EG(BASE, """(event EventBeginPlay
  (set! HP @MaxHP)
  (set! HomeLocation (Transformation|GetActorLocation))
  (Class|BPCBarker|Setup :self @Barker :Speaker @SpeakerId :Display @DisplayName :Color @BodyColor :Cooldown 0.0)
  (CallFunction|ApplyTint)
  (CallFunction|SetRunning :Run false)
  (CallFunction|SetupHPBar)
  (CallFunction|SetupNameTag)
  (CallFunction|OnSetup))

(event EventTick (DeltaSeconds)
  (CallFunction|UpdateHPBar)
  (CallFunction|UpdateNameTag)
  (if (not @bDead)
    (CallFunction|OnTick :Dt DeltaSeconds)))

(event Game|Damage|EventAnyDamage (Damage DamageType InstigatedBy DamageCauser)
  (CallFunction|HandleDamage :Damage Damage :Causer DamageCauser))"""),

    F(BASE, "ApplyTint", """(fn ApplyTint ()
  (bind (r g b a) (Utilities|Struct|BreakLinearColor @BodyColor))
  (Rendering|Material|SetVectorParameterValueonMaterials :self @Character:Mesh :ParameterName "Tint"
     :ParameterValue (Math|Vector|MakeVector r g b)))"""),

    F(BASE, "HandleDamage", """(fn HandleDamage (Damage Causer)
  (if @bDead
    (return))
  (bind dmg (CallFunction|OnModifyDamage :Damage Damage :Causer Causer))
  (if (<= dmg 0.0)
    (return))
  (set! HP (Math|Float|Max(Float) (- @HP dmg) 0.0))
  (bind here (Transformation|GetActorLocation))
  (AI|Perception|ReportDamageEvent :DamagedActor self :Instigator Causer :DamageAmount dmg :EventLocation here :HitLocation here)
  (CallFunction|EmitNoise :Tag "Combat" :Range T.CombatNoiseRange)
  (CallFunction|OnHurt :Damage dmg :Causer Causer)
  (CallFunction|ShowHPBar :Seconds T.EnemyHPBarTime)
  (if (<= @HP 0.0)
    (CallFunction|Die :Killer Causer))
  (bind cc (Utilities|Casting|CastToBP_HMCharacter :Object Causer)
    (:then
      (CallFunction|OnDealtDamage :self cc :Target self))
    (:CastFailed)))"""),

    F(BASE, "OnModifyDamage", """(fn OnModifyDamage (Damage Causer)
  (return Damage))"""),

    F(BASE, "EmitNoise", """(fn EmitNoise (Tag Range)
  (AI|Perception|ReportNoiseEvent :NoiseLocation (Transformation|GetActorLocation) :Loudness 1.0 :Instigator self :MaxRange Range :Tag Tag))"""),

    F(BASE, "Die", """(fn Die (Killer)
  (if @bDead
    (return))
  (set! bDead true)
  (set! HP 0.0)
  (CallFunction|OnDeath :Killer Killer))"""),

    F(BASE, "OnDeath", """(fn OnDeath (Killer)
  (CallFunction|Ragdoll))"""),

    F(BASE, "Ragdoll", """(fn Ragdoll ()
  (bind cm @Character:CharacterMovement)
  (Components|Movement|StopMovementImmediately :self cm)
  (Pawn|Components|CharacterMovement|DisableMovement :self cm)
  (Pawn|DetachfromControllerPendingDestroy)
  (Collision|SetCollisionEnabled :self @Character:CapsuleComponent :NewType "NoCollision")
  (Collision|SetCollisionProfileName :self @Character:Mesh :InCollisionProfileName "Ragdoll")
  (Physics|SetSimulatePhysics :self @Character:Mesh :bSimulate true)
  (Actor|SetLifeSpan :InLifespan 30.0))"""),

    F(BASE, "Say", """(fn Say (EventName Cooldown)
  (if @bDead
    (return false))
  (bind said (Class|BPCBarker|BarkName :self @Barker :EventName EventName :Cooldown Cooldown))
  (return said))"""),

    F(BASE, "SetAIState", """(fn SetAIState (Tag)
  (set! AIStateTag Tag))""", ins=[("Tag", "FGameplayTag")]),

    F(BASE, "IsEnemyOf", """(fn IsEnemyOf (Other)
  (bind o (Utilities|Casting|CastToBP_HMCharacter :Object Other)
    (:then
      (bind ot (CallFunction|TeamId :self o))
      (bind alive (CallFunction|IsAlive :self o))
      (return (and alive (and (!= @Team 2) (and (!= ot 2) (!= ot @Team))))))
    (:CastFailed
      (return false))))"""),

    F(BASE, "IsAlive", """(fn IsAlive ()
  (return (not @bDead)))"""),

    F(BASE, "TeamId", """(fn TeamId ()
  (return @Team))"""),

    F(BASE, "HPRatio", """(fn HPRatio ()
  (return (/ @HP (Math|Float|Max(Float) @MaxHP 1.0))))"""),

    F(BASE, "SetRunning", """(fn SetRunning (Run)
  (set! bRunning Run)
  (bind base (select Run @RunSpeed @WalkSpeed))
  (Class|CharacterMovementComponent|SetMaxWalkSpeed :self @Character:CharacterMovement
     :MaxWalkSpeed (* base @SpeedScale)))"""),

    # speed multiplier on top of walk / run (the player's off-road factor); re-applies the current gait
    # the line under the boss bar; only BP_Warden fills it
    F(BASE, "BossStatus", """(fn BossStatus ()
  (return ""))"""),

    F(BASE, "SetSpeedScale", """(fn SetSpeedScale (Scale)
  (if (== Scale @SpeedScale)
    (return))
  (set! SpeedScale Scale)
  (CallFunction|SetRunning :Run @bRunning))"""),

    # Placed level instances keep the component defaults they were saved with (debug.md: the shop board),
    # so the bar is configured here at runtime instead of relying on the component template alone.
    F(BASE, "SetupHPBar", """(fn SetupHPBar ()
  (Rendering|SetVisibility :self @HPBarWidget :bNewVisibility false)
  (if (!= @Team 1)
    (return))
  (UserInterface|SetWidgetSpace :self @HPBarWidget :NewSpace "Screen")
  (UserInterface|SetDrawSize :self @HPBarWidget :Size (Math|Vector2D|MakeVector2D 110.0 12.0))
  (Transformation|SetRelativeLocation :self @HPBarWidget :NewLocation (Math|Vector|MakeVector 0.0 0.0 118.0))
  (bind wd (UserInterface|CreateWidget :Class "/Game/Hollowmere/UI/WBP_EnemyHP.WBP_EnemyHP_C" :OwningPlayer (Game|GetPlayerController :PlayerIndex 0)))
  (UserInterface|SetWidget :self @HPBarWidget :Widget wd))"""),

    # name over the head: red for enemies, blue for Rook, warm white for villagers and Mira; set up at
    # runtime for the same reason as the health bar (placed instances keep old component defaults)
    F(BASE, "SetupNameTag", """(fn SetupNameTag ()
  (Rendering|SetVisibility :self @NameWidget :bNewVisibility false)
  (if (not @bShowNameTag)
    (return))
  (UserInterface|SetWidgetSpace :self @NameWidget :NewSpace "Screen")
  (UserInterface|SetDrawSize :self @NameWidget :Size (Math|Vector2D|MakeVector2D 220.0 24.0))
  (bind z (select (== @Team 1) 140.0 120.0))
  (Transformation|SetRelativeLocation :self @NameWidget :NewLocation (Math|Vector|MakeVector 0.0 0.0 z))
  (bind wd (UserInterface|CreateWidget :Class "/Game/Hollowmere/UI/WBP_NameTag.WBP_NameTag_C" :OwningPlayer (Game|GetPlayerController :PlayerIndex 0)))
  (UserInterface|SetWidget :self @NameWidget :Widget wd)
  (bind tag (Utilities|Casting|CastToWBP_NameTag :Object wd)
    (:then
      (if (== @Team 1)
        (Class|WBPNameTag|SetName :self tag :Name @DisplayName :Color (Utilities|Struct|MakeLinearColor :R 1.0 :G 0.42 :B 0.36 :A 1.0))
        (return))
      (if (== @Team 0)
        (Class|WBPNameTag|SetName :self tag :Name @DisplayName :Color (Utilities|Struct|MakeLinearColor :R 0.55 :G 0.78 :B 1.0 :A 1.0))
        (return))
      (Class|WBPNameTag|SetName :self tag :Name @DisplayName :Color (Utilities|Struct|MakeLinearColor :R 1.0 :G 0.95 :B 0.82 :A 1.0)))
    (:CastFailed)))"""),

    # every 0.25 s: visible while alive and within NameTagRange of the player
    F(BASE, "UpdateNameTag", """(fn UpdateNameTag ()
  (if (not @bShowNameTag)
    (return))
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (if (< now @NextNameCheck)
    (return))
  (set! NextNameCheck (+ now 0.25))
  (bind player (Game|GetPlayerCharacter :PlayerIndex 0))
  (bind d (Transformation|GetDistanceTo :self self :OtherActor player))
  (Rendering|SetVisibility :self @NameWidget :bNewVisibility (and (not @bDead) (< d T.NameTagRange))))"""),

    F(BASE, "ShowHPBar", """(fn ShowHPBar (Seconds)
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (set! HPBarUntil (Math|Float|Max(Float) @HPBarUntil (+ now Seconds))))"""),

    # enemies only (Team 1): every 0.25 s check sight, then show the bar while HPBarUntil is ahead
    F(BASE, "UpdateHPBar", """(fn UpdateHPBar ()
  (if (!= @Team 1)
    (return))
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (if (>= now @NextHPCheck)
    (set! NextHPCheck (+ now 0.25))
    (CallFunction|CheckSeesPlayer))
  (bind vis (and (not @bDead) (< now @HPBarUntil)))
  (Rendering|SetVisibility :self @HPBarWidget :bNewVisibility vis)
  (if (not vis)
    (return))
  (bind ratio (CallFunction|HPRatio))
  (bind w (UserInterface|GetUserWidgetObject :self @HPBarWidget))
  (bind hw (Utilities|Casting|CastToWBP_EnemyHP :Object w)
    (:then
      (Class|WBPEnemyHP|SetRatio :self hw :R ratio))
    (:CastFailed)))"""),

    # "sees me": the player is among the actors this pawn's AI controller currently perceives by sight
    F(BASE, "CheckSeesPlayer", """(fn CheckSeesPlayer ()
  (if @bDead
    (return))
  (bind player (Game|GetPlayerCharacter :PlayerIndex 0))
  (bind ai (Utilities|Casting|CastToAIController :Object (Pawn|GetController))
    (:then
      (bind pc (AI|Perception|GetAIPerceptionComponent :self ai))
      (bind seen (AI|Perception|GetCurrentlyPerceivedActors :self pc :SenseToUse "/Script/AIModule.AISense_Sight"))
      (if (Utilities|Array|ContainsItem seen player)
        (CallFunction|ShowHPBar :Seconds T.EnemyHPBarTime)))
    (:CastFailed)))"""),

    F(BASE, "HealBy", """(fn HealBy (Amount)
  (set! HP (Math|Float|Min(Float) (+ @HP Amount) @MaxHP)))"""),
    CMP(BASE),
]


# ----------------------------------------------------------------------------- player
def player_defaults():
    bp = PLAYER
    hmlib.set_cdo(bp, "bShowNameTag", "False")   # no name tag over the player
    hmlib.cprop(bp, "CameraBoom", "TargetArmLength", "380.0")
    hmlib.cprop(bp, "CameraBoom", "bUsePawnControlRotation", "True")
    hmlib.cprop(bp, "CameraBoom", "SocketOffset", "(X=0,Y=55,Z=65)")
    hmlib.cprop(bp, "CameraBoom", "bEnableCameraLag", "True")
    hmlib.cprop(bp, "CameraBoom", "CameraLagSpeed", "12.0")
    hmlib.cprop(bp, "FollowCamera", "bUsePawnControlRotation", "False")
    hmlib.cdo_comp(bp, "character_movement", orient_rotation_to_movement=True,
                   use_controller_desired_rotation=False, jump_z_velocity=520.0, air_control=0.35)
    hmlib.set_cdo(bp, "Team", "0")
    hmlib.set_cdo(bp, "SpeakerId", "Player")
    hmlib.set_cdo(bp, "DisplayName", 'NSLOCTEXT("Hollowmere", "PlayerName", "You")')
    hmlib.set_cdo(bp, "BodyColor", "(R=0.10,G=0.38,B=0.42,A=1.0)")
    hmlib.set_cdo(bp, "AutoPossessPlayer", "Player0")


PLAYER_JOBS = [
    player_defaults,
    O(PLAYER, "OnSetup", """(fn OnSetup ()
  (set! MaxHP T.PlayerHP)
  (set! HP T.PlayerHP)
  (set! WalkSpeed T.PlayerWalkSpeed)
  (set! RunSpeed T.PlayerSprintSpeed)
  (CallFunction|SetRunning :Run false)
  (set! Gold T.StartGold)
  (Utilities|Array|Clear @ItemCounts)
  (for i (range (Utilities|Array|Length (DataTable|GetDataTableRowNames :Table "%s")))
    (Utilities|Array|Add @ItemCounts 0))
  (bind pc (Game|GetPlayerController :PlayerIndex 0))
  (bind sub (PlayerController|LocalPlayerSubsystems|GetEnhancedInputLocalPlayerSubsystem :PlayerController pc))
  (Input|AddMappingContext :self sub :MappingContext "/Game/Hollowmere/Input/IMC_Hollow.IMC_Hollow" :Priority 0)
  (set! TimeActor (Actor|GetActorOfClass :ActorClass "%s"))
  (set! HUD (UserInterface|CreateWidget :Class "/Game/Hollowmere/UI/WBP_HUD.WBP_HUD_C" :OwningPlayer pc))
  (UserInterface|Viewport|AddtoViewport :self @HUD :ZOrder 0)
  (Class|WBPHUD|Init :self @HUD :P self))""" % (DT_ITEMS, TOD_C)),

    # half speed (PlayerOffRoadFactor) unless standing on a road piece; kept while in the air. 0.3 s of grace
    # off the road, so the few spots where the ground pokes through a road piece do not make the player stutter
    O(PLAYER, "OnTick", """(fn OnTick (Dt)
  (if (Movement|IsFalling :self @Character:CharacterMovement)
    (return))
  (bind ba (Pawn|GetMovementBaseActor :Pawn self))
  (bind road (Utilities|Casting|CastToBP_RoadSegment :Object ba)
    (:then
      (set! OffRoadTime 0.0)
      (CallFunction|SetSpeedScale :Scale 1.0))
    (:CastFailed
      (set! OffRoadTime (+ @OffRoadTime Dt))
      (if (> @OffRoadTime 0.3)
        (if (== @SpeedScale 1.0)
          (CallFunction|Note :Msg "Slowed because of grass" :Seconds 2.5))
        (CallFunction|SetSpeedScale :Scale T.PlayerOffRoadFactor)))))"""),

    F(PLAYER, "InMove", """(fn InMove (Value)
  (if (or @bDead @bShopOpen)
    (return))
  (bind (vx vy) (Math|Vector2D|BreakVector2D Value))
  (bind rot (Pawn|GetControlRotation :self (Pawn|GetController)))
  (bind yawRot (Math|Rotator|MakeRotator :Roll 0.0 :Pitch 0.0 :Yaw (.yaw rot)))
  (Pawn|Input|AddMovementInput :WorldDirection (Math|Vector|GetForwardVector yawRot) :ScaleValue vy)
  (Pawn|Input|AddMovementInput :WorldDirection (Math|Vector|GetRightVector yawRot) :ScaleValue vx))"""),

    F(PLAYER, "InLook", """(fn InLook (Value)
  (if @bShopOpen
    (return))
  (bind (vx vy) (Math|Vector2D|BreakVector2D Value))
  (Pawn|Input|AddControllerYawInput :Val vx)
  (Pawn|Input|AddControllerPitchInput :Val (- vy)))"""),

    F(PLAYER, "InJump", """(fn InJump ()
  (if (not (or @bDead @bShopOpen))
    (Character|Jump)))"""),

    F(PLAYER, "InSprint", """(fn InSprint (On)
  (CallFunction|SetRunning :Run On))"""),

    F(PLAYER, "InAttack", """(fn InAttack ()
  (if (or @bDead @bShopOpen)
    (return))
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (if (< now @NextAttack)
    (return))
  (set! NextAttack (+ now T.PlayerMeleeCooldown))
  (bind rot (Pawn|GetControlRotation :self (Pawn|GetController)))
  (Transformation|SetActorRotation :NewRotation (Math|Rotator|MakeRotator :Roll 0.0 :Pitch 0.0 :Yaw (.yaw rot)))
  (Animation|PlayAnimMontage :AnimMontage "/Game/Hollowmere/Anim/AM_Lunge.AM_Lunge" :InPlayRate 1.5)
  (CallFunction|EmitNoise :Tag "Combat" :Range T.CombatNoiseRange)
  (bind loc (Transformation|GetActorLocation))
  (bind fwd (Transformation|GetActorForwardVector))
  (bind all (Actor|GetAllActorsOfClass :ActorClass "%s"))
  (for a all
    (if (CallFunction|IsEnemyOf :Other a)
      (bind to (- (Transformation|GetActorLocation :self a) loc))
      (if (and (< (Math|Vector|VectorLength to) (+ T.PlayerMeleeRange 40.0))
               (> (Math|Vector|DotProduct fwd (Math|Vector|Normalize to)) 0.25))
        (Game|Damage|ApplyDamage :DamagedActor a :BaseDamage T.PlayerMeleeDamage :EventInstigator (Pawn|GetController) :DamageCauser self)))))""" % CHAR_C),

    F(PLAYER, "InBolt", """(fn InBolt ()
  (if (or @bDead @bShopOpen)
    (return))
  (bind now (Utilities|Time|GetGameTimeinSeconds))
  (if (< now @NextBolt)
    (return))
  (set! NextBolt (+ now T.PlayerBoltCooldown))
  (bind rot (Pawn|GetControlRotation :self (Pawn|GetController)))
  (Transformation|SetActorRotation :NewRotation (Math|Rotator|MakeRotator :Roll 0.0 :Pitch 0.0 :Yaw (.yaw rot)))
  (Animation|PlayAnimMontage :AnimMontage "/Game/Hollowmere/Anim/AM_Throw.AM_Throw" :InPlayRate 1.5)
  (Utilities|Time|SetTimerbyFunctionName :Object self :FunctionName "ReleaseBolt" :Time 0.22 :bLooping false))"""),

    # AM_Throw at 1.5x releases at 0.36 / 1.5 = 0.24 s; aim is read here so it follows the camera
    F(PLAYER, "ReleaseBolt", """(fn ReleaseBolt ()
  (if (or @bDead @bShopOpen)
    (return))
  (bind rot (Pawn|GetControlRotation :self (Pawn|GetController)))
  (bind yawRot (Math|Rotator|MakeRotator :Roll 0.0 :Pitch 0.0 :Yaw (.yaw rot)))
  (Transformation|SetActorRotation :NewRotation yawRot)
  (bind start (+ (Transformation|GetActorLocation) (+ (* (Math|Vector|GetForwardVector yawRot) 70.0) (Math|Vector|MakeVector 0.0 0.0 40.0))))
  (set! AimRot (Math|Rotator|MakeRotator :Roll 0.0 :Pitch (+ (.pitch rot) 3.0) :Yaw (.yaw rot)))
  (if (CallFunction|IsEnemyOf :Other @CurrentTarget)
    (bind tl (Transformation|GetActorLocation :self @CurrentTarget))
    (if (and (> (Math|Vector|DotProduct (Math|Vector|Normalize (- tl start)) (Math|Vector|GetForwardVector rot)) 0.93)
             (< (Math|Vector|VectorLength (- tl start)) 3000.0))
      (set! AimRot (Math|Rotator|FindLookatRotation start tl))))
  (CallFunction|EmitNoise :Tag "Combat" :Range T.CombatNoiseRange)
  (bind spawned (Game|SpawnActorfromClass :Class "%s"
     :SpawnTransform (Math|Transform|MakeTransform :Location start :Rotation @AimRot)
     :CollisionHandlingOverride "AlwaysSpawn" :Owner self))
  (bind pr (Utilities|Casting|CastToBP_Projectile :Object spawned)
    (:then
      (Class|BPProjectile|Launch :self pr :Dmg T.PlayerBoltDamage :TeamIn 0 :KindIn 0 :SpeedIn 3000.0 :GravityIn 0.0))
    (:CastFailed)))""" % PROJ_C),

    F(PLAYER, "InTimeSkip", """(fn InTimeSkip ()
  (Class|BPTimeOfDay|SkipHours :self @TimeActor :H 1.0)
  (CallFunction|Toast :Msg "+1 hour" :Seconds 1.0))"""),

    F(PLAYER, "InCmd", """(fn InCmd (Cmd)
  (set! RookCmd Cmd)
  (CallFunction|ReceiveCommand :self @Rook :Cmd Cmd)
  (if (== Cmd 0)
    (CallFunction|Toast :Msg "Rook's following" :Seconds 1.5)
    (return))
  (if (== Cmd 1)
    (CallFunction|Toast :Msg "Rook stopped" :Seconds 1.5)
    (return))
  (CallFunction|Toast :Msg "Rook's attacking" :Seconds 1.5))"""),

    F(PLAYER, "Note", """(fn Note (Msg Seconds)
  (Class|WBPHUD|ShowNote :self @HUD :Msg Msg :Seconds Seconds))"""),

    F(PLAYER, "ShowSubtitle", """(fn ShowSubtitle (Speaker Color Line Opacity)
  (Class|WBPHUD|PushSubtitle :self @HUD :Speaker Speaker :Color Color :Line Line :Opacity Opacity))"""),

    F(PLAYER, "Blur", """(fn Blur (Seconds)
  (Class|WBPHUD|ShowBlur :self @HUD :Seconds Seconds))"""),

    F(PLAYER, "Toast", """(fn Toast (Msg Seconds)
  (Class|WBPHUD|ShowToast :self @HUD :Msg Msg :Seconds Seconds))"""),

    F(PLAYER, "AddGold", """(fn AddGold (Amount)
  (set! Gold (Math|Integer|Max(Integer) (+ @Gold Amount) 0)))"""),

    O(PLAYER, "OnDealtDamage", """(fn OnDealtDamage (Target)
  (set! CurrentTarget Target))"""),

    O(PLAYER, "OnDeath", """(fn OnDeath (Killer)
  (CallFunction|Toast :Msg "You were knocked out..." :Seconds 3.0)
  (Animation|PlayAnimMontage :AnimMontage "/MoverExamples/Characters/Mannequins/Animations/Manny/MM_Death_Front_03_ExtractedRM_Montage.MM_Death_Front_03_ExtractedRM_Montage")
  (Utilities|Time|SetTimerbyFunctionName :Object self :FunctionName "Respawn" :Time 3.0 :bLooping false))"""),

    F(PLAYER, "Respawn", """(fn Respawn ()
  (bind ps (Actor|GetActorOfClass :ActorClass "/Script/Engine.PlayerStart"))
  (Transformation|Teleport :DestLocation (Transformation|GetActorLocation :self ps) :DestRotation (Transformation|GetActorRotation :self ps))
  (Animation|StopAnimMontage)
  (set! HP @MaxHP)
  (set! bDead false)
  (set! Gold (Math|Float|Truncate (* @Gold 0.8)))
  (CallFunction|Toast :Msg "You wake up at the village gate (-20% gold)." :Seconds 3.0))"""),
    CMP(PLAYER),
]


# ----------------------------------------------------------------------------- input glue
GLUE = [  # (action, exec pin, handler, {param: value or "@ActionValue"})
    ("IA_Move", "Triggered", "InMove", {"Value": "@ActionValue"}),
    ("IA_Look", "Triggered", "InLook", {"Value": "@ActionValue"}),
    ("IA_Jump", "Started", "InJump", {}),
    ("IA_Sprint", "Started", "InSprint", {"On": "true"}),
    ("IA_Sprint", "Completed", "InSprint", {"On": "false"}),
    ("IA_Attack", "Started", "InAttack", {}),
    ("IA_Bolt", "Started", "InBolt", {}),
    ("IA_Interact", "Started", "InInteract", {}),
    ("IA_CmdFollow", "Started", "InCmd", {"Cmd": "0"}),
    ("IA_CmdStay", "Started", "InCmd", {"Cmd": "1"}),
    ("IA_CmdAttack", "Started", "InCmd", {"Cmd": "2"}),
    ("IA_UIUp", "Started", "InUI", {"Code": "0"}),
    ("IA_UIDown", "Started", "InUI", {"Code": "1"}),
    ("IA_UIBuy", "Started", "InUI", {"Code": "2"}),
    ("IA_UISell", "Started", "InUI", {"Code": "3"}),
    ("IA_UIClose", "Started", "InUI", {"Code": "4"}),
    ("IA_TimeSkip", "Started", "InTimeSkip", {}),
]


def player_glue():
    """Enhanced Input event nodes -> handler functions (the DSL cannot create input-action events),
    built node by node with create_node_by_key / connect_nodes."""
    bp, gname = PLAYER, "EventGraph"
    hmlib.wipe(bp, gname, keep=())
    events = {}
    y = 0.0
    def spawn_key(search, must):
        # create_node_by_key only knows spawners that discover_nodes has listed in this session
        for m in BS.discover_nodes(bp, search, "", 30):
            if must in m.spawner_key:
                return m.spawner_key
        return ""

    for action, pin, handler, params in GLUE:
        if action not in events:
            events[action] = BS.create_node_by_key(
                bp, gname, spawn_key(action, "K2Node_EnhancedInputAction|" + action), 0.0, y)
            if not events[action]:
                print("  !! event node failed", action)
            # the spawner matches by name only: the MoverExamples plugin has its own IA_Move / IA_Look / IA_Jump,
            # so bind the node to our asset explicitly, then rebuild its pins (IA_Move is Axis2D, the plugin's is Axis3D)
            BS.configure_node(bp, gname, events[action], "InputAction", "{0}/{1}.{1}".format(INPUT_DIR, action))
            BS.refresh_node(bp, gname, events[action], False)
        # "FUNC Self::X" keys from discover_nodes do not create nodes; the generated-class form does
        call = BS.create_node_by_key(bp, gname, "FUNC BP_Player_C::" + handler, 420.0, y)
        if not call:
            print("  !! call node failed", handler)
        y += 220.0
        ok = BS.connect_nodes(bp, gname, events[action], pin, call, "execute")
        if not ok:
            print("  !! connect", action, pin, "->", handler)
        for p, v in params.items():
            if v == "@ActionValue":
                if not BS.connect_nodes(bp, gname, events[action], "ActionValue", call, p):
                    print("  !! connect value", action, "->", handler, p)
            elif not BS.set_node_pin_value(bp, gname, call, p, v):
                print("  !! pin value", handler, p, v)
    print("glue nodes:", len(hmlib.nodes_of(bp, gname)))


GLUE_JOBS = [player_glue, CMP(PLAYER)]


# ----------------------------------------------------------------------------- projectile
def proj_components():
    bp = PROJ
    hmlib.comp(bp, "SphereComponent", "Sphere")
    BS.set_root_component(bp, "Sphere")
    hmlib.cprop(bp, "Sphere", "SphereRadius", "12.0")
    hmlib.collision(bp, "Sphere", "BlockAllDynamic")
    hmlib.comp(bp, "StaticMeshComponent", "Mesh", "Sphere")
    hmlib.cprop(bp, "Mesh", "StaticMesh", "/Engine/BasicShapes/Sphere.Sphere")
    hmlib.cprop(bp, "Mesh", "RelativeScale3D", "(X=0.2,Y=0.2,Z=0.2)")
    hmlib.cprop(bp, "Mesh", "OverrideMaterials", "({}/MI_Lamp.MI_Lamp)".format(MAT))
    hmlib.collision(bp, "Mesh", "NoCollision")
    hmlib.comp(bp, "ProjectileMovementComponent", "Move")
    hmlib.cprop(bp, "Move", "InitialSpeed", "2500.0")
    hmlib.cprop(bp, "Move", "MaxSpeed", "4000.0")
    hmlib.cprop(bp, "Move", "ProjectileGravityScale", "0.0")
    hmlib.cprop(bp, "Move", "bRotationFollowsVelocity", "True")


PROJ_JOBS = [
    proj_components,
    # The sphere uses BlockAllDynamic, which also blocks the Visibility trace channel that AI sight uses:
    # an arrow flying along the archer's line of sight hid the player from it for a moment (TargetVisible
    # flickered off, the archer started to chase). Traces now pass through; hits on pawns still work.
    EG(PROJ, """(event EventBeginPlay
  (Actor|SetLifeSpan :InLifespan 5.0)
  (Collision|IgnoreActorwhenMoving :self @Sphere :Actor (Actor|GetOwner) :bShouldIgnore true)
  (Collision|SetCollisionResponsetoChannel :self @Sphere :Channel "ECC_Visibility" :NewResponse "ECR_Ignore")
  (Collision|SetCollisionResponsetoChannel :self @Sphere :Channel "ECC_Camera" :NewResponse "ECR_Ignore"))

(event Collision|EventHit (MyComp Other OtherComp bSelfMoved HitLocation HitNormal NormalImpulse Hit)
  (if (not @bSpent)
    (set! bSpent true)
    (Rendering|SetVisibility :self @Mesh :bNewVisibility false)
    (Actor|SetLifeSpan :InLifespan 0.1)
    (bind ch (Utilities|Casting|CastToBP_HMCharacter :Object Other)
      (:then
        (bind tt (Class|BPHMCharacter|TeamId :self ch))
        (if (and (Class|BPHMCharacter|IsAlive :self ch) (and (!= tt @Team) (!= tt 2)))
          (Game|Damage|ApplyDamage :DamagedActor ch :BaseDamage @Damage :DamageCauser (Actor|GetOwner))))
      (:CastFailed))))"""),

    F(PROJ, "Launch", """(fn Launch (Dmg TeamIn KindIn SpeedIn GravityIn)
  (set! Damage Dmg)
  (set! Team TeamIn)
  (set! Kind KindIn)
  (set! Speed SpeedIn)
  (set! Gravity GravityIn)
  (Game|Components|ProjectileMovement|SetVelocityinLocalSpace :self @Move :NewVelocity (Math|Vector|MakeVector @Speed 0.0 0.0))
  (Class|ProjectileMovementComponent|SetProjectileGravityScale :self @Move :ProjectileGravityScale @Gravity)
  (if (== @Kind 1)
    (Transformation|SetRelativeScale3D :self @Mesh :NewScale3D (Math|Vector|MakeVector 0.7 0.05 0.05))
    (Rendering|Material|SetMaterial :self @Mesh :ElementIndex 0 :Material "%s/MI_Wood.MI_Wood"))
  (if (== @Kind 2)
    (Rendering|Material|SetMaterial :self @Mesh :ElementIndex 0 :Material "%s/MI_Water.MI_Water"))
  (if (== @Kind 3)
    (Transformation|SetRelativeScale3D :self @Mesh :NewScale3D (Math|Vector|MakeVector 0.8 0.8 0.8))
    (Rendering|Material|SetMaterial :self @Mesh :ElementIndex 0 :Material "%s/MI_DarkStone.MI_DarkStone")
    (Components|Sphere|SetSphereRadius :self @Sphere :InSphereRadius 40.0)))""" % (MAT, MAT, MAT)),
    CMP(PROJ),
]


# ----------------------------------------------------------------------------- game mode
def gm_defaults():
    hmlib.set_cdo(GM, "DefaultPawnClass", PLAYER_C)
    gm_cls = hmlib.resolve_class(GM + ".BP_HollowGameMode_C")
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    world.get_world_settings().set_editor_property("default_game_mode", gm_cls)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    print("world GameMode override:", world.get_world_settings().get_editor_property("default_game_mode"))


GM_JOBS = [
    F(GM, "CleanTokens", """(fn CleanTokens ()
  (Utilities|Array|Clear @Keep)
  (for t @Tokens
    (bind c (Utilities|Casting|CastToBP_HMCharacter :Object t)
      (:then
        (if (Class|BPHMCharacter|IsAlive :self c)
          (Utilities|Array|Add @Keep t)))
      (:CastFailed)))
  (set! Tokens @Keep))"""),
    F(GM, "TryAcquireToken", """(fn TryAcquireToken (Requester)
  (CallFunction|CleanTokens)
  (if (Utilities|Array|ContainsItem @Tokens Requester)
    (return true))
  (if (< (Utilities|Array|Length @Tokens) T.BanditMaxMeleeTokens)
    (Utilities|Array|Add @Tokens Requester)
    (return true))
  (return false))"""),
    F(GM, "ReleaseToken", """(fn ReleaseToken (Requester)
  (Utilities|Array|RemoveItem @Tokens Requester))"""),
    F(GM, "HasToken", """(fn HasToken (Requester)
  (return (Utilities|Array|ContainsItem @Tokens Requester)))"""),
    CMP(GM),
    gm_defaults,
]


# ----------------------------------------------------------------------------- HUD layout
BOSS_W = 640.0   # boss bar width in px; PlaceMarks puts the phase lines at this width x the phase percent
FONT = '(FontObject="/Script/Engine.Font\'/Engine/EngineFonts/Roboto.Roboto\'",TypefaceFontName="{face}",Size={size})'


def hud_layout():
    WS = unreal.WidgetService
    w = HUD

    def add(kind, name, parent):
        if not WS.widget_exists(w, name):
            r = WS.add_component(w, kind, name, parent)
            if not r.success:
                print("  !! add", name, r.error_message)

    def prop(name, p, v):
        if not WS.set_property(w, name, p, v):
            print("  !! set", name, p, v)

    def text(name, parent, size, face="Regular", color="(R=1,G=1,B=1,A=1)", value=""):
        add("TextBlock", name, parent)
        prop(name, "Font", FONT.format(face=face, size=size))
        prop(name, "ColorAndOpacity", "(SpecifiedColor=%s)" % color)
        prop(name, "ShadowOffset", "(X=1.5,Y=1.5)")
        prop(name, "ShadowColorAndOpacity", "(R=0,G=0,B=0,A=0.85)")
        if value:
            prop(name, "Text", value)

    def place(name, anchors, offsets, align, auto=True):
        prop(name, "Slot.LayoutData", "(Offsets=(Left={},Top={},Right={},Bottom={}),Anchors=(Minimum=(X={},Y={}),"
             "Maximum=(X={},Y={})),Alignment=(X={},Y={}))".format(*offsets, *anchors, *anchors, *align))
        prop(name, "Slot.bAutoSize", "True" if auto else "False")

    add("CanvasPanel", "Root", "")
    # top-left status block
    add("VerticalBox", "StatusBox", "Root")
    place("StatusBox", (0, 0), (24, 18, 0, 0), (0, 0))
    text("ClockText", "StatusBox", 22, "Bold", value="Day 1   07:30")
    text("GoldText", "StatusBox", 18, "Bold", "(R=1,G=0.78,B=0.25,A=1)", "Gold  120")
    text("RookText", "StatusBox", 15, "Regular", "(R=0.55,G=0.75,B=1,A=1)", "Rook: FOLLOW")
    text("HintText", "StatusBox", 11, "Regular", "(R=0.85,G=0.85,B=0.85,A=0.8)",
         "WASD move  Shift sprint  Space jump  LMB strike  RMB bolt  E talk/trade  1/2/3 Rook  T +1 hour")
    # bottom-left health
    add("VerticalBox", "HPBox", "Root")
    place("HPBox", (0, 1), (24, -30, 300, 46), (0, 1), auto=False)
    text("HPText", "HPBox", 16, "Bold", value="HP 100 / 100")
    add("ProgressBar", "HPBar", "HPBox")
    prop("HPBar", "Percent", "1.0")
    prop("HPBar", "Slot.Size", "(SizeRule=Fill,Value=1.0)")
    prop("HPBar", "FillColorAndOpacity", "(R=0.85,G=0.12,B=0.1,A=1)")
    # boss bar (top centre)
    add("VerticalBox", "BossBox", "Root")
    place("BossBox", (0.5, 0), (0, 20, BOSS_W, 76), (0.5, 0), auto=False)
    text("BossName", "BossBox", 20, "Bold", "(R=1,G=0.55,B=0.55,A=1)", "THE WARDEN")
    prop("BossName", "Slot.HorizontalAlignment", "HAlign_Center")
    add("Overlay", "BossBarBox", "BossBox")
    prop("BossBarBox", "Slot.Size", "(SizeRule=Fill,Value=1.0)")
    add("ProgressBar", "BossBar", "BossBarBox")
    if not WS.reparent_widget(w, "BossBar", "BossBarBox"):
        print("  (BossBar already in BossBarBox)")
    prop("BossBar", "Percent", "1.0")
    prop("BossBar", "Slot.HorizontalAlignment", "HAlign_Fill")
    prop("BossBar", "Slot.VerticalAlignment", "VAlign_Fill")
    prop("BossBar", "FillColorAndOpacity", "(R=0.55,G=0.05,B=0.6,A=1)")
    # black lines where the Warden turns angrier (BossPhase2Pct, BossPhase3Pct); PlaceMarks moves them there
    for m in ("BossMark2", "BossMark3"):
        add("Image", m, "BossBarBox")
        prop(m, "ColorAndOpacity", "(R=0,G=0,B=0,A=1)")
        prop(m, "Brush", "(ImageSize=(X=4,Y=24))")
        prop(m, "Slot.HorizontalAlignment", "HAlign_Left")
        prop(m, "Slot.VerticalAlignment", "VAlign_Fill")
    text("BossState", "BossBox", 14, "Bold", "(R=1,G=0.85,B=0.6,A=1)", "PHASE 1")
    prop("BossState", "Slot.HorizontalAlignment", "HAlign_Center")
    prop("BossBox", "Visibility", "Collapsed")
    # full-screen blur under every HUD element (ZOrder -10): the Warden's phase-shift smash
    add("BackgroundBlur", "ScreenBlur", "Root")
    prop("ScreenBlur", "Slot.LayoutData", "(Offsets=(Left=0,Top=0,Right=0,Bottom=0),Anchors=(Minimum=(X=0,Y=0),"
         "Maximum=(X=1,Y=1)),Alignment=(X=0,Y=0))")
    prop("ScreenBlur", "Slot.ZOrder", "-10")
    prop("ScreenBlur", "BlurStrength", "0.0")
    prop("ScreenBlur", "Visibility", "Collapsed")
    # prompt + toast (centre)
    text("PromptText", "Root", 18, "Bold", "(R=1,G=0.95,B=0.7,A=1)")
    place("PromptText", (0.5, 0.66), (0, 0, 0, 0), (0.5, 0.5))
    text("ToastText", "Root", 26, "Bold", "(R=1,G=1,B=1,A=1)")
    place("ToastText", (0.5, 0.28), (0, 0, 0, 0), (0.5, 0.5))
    prop("ToastText", "Visibility", "Hidden")
    # small note (e.g. "Slowed because of grass"), above the subtitles
    text("NoteText", "Root", 15, "Regular", "(R=0.85,G=0.95,B=0.75,A=1)")
    place("NoteText", (0.5, 0.80), (0, 0, 0, 0), (0.5, 0.5))
    prop("NoteText", "Visibility", "Hidden")
    # subtitles (bottom centre): max 2 lines, name in speaker colour + line
    add("VerticalBox", "SubBox", "Root")
    place("SubBox", (0.5, 1), (0, -48, 0, 0), (0.5, 1))
    for i in (0, 1):
        add("HorizontalBox", "Sub%d" % i, "SubBox")
        text("Sub%dName" % i, "Sub%d" % i, 19, "Bold")
        text("Sub%dLine" % i, "Sub%d" % i, 19, "Regular")
        prop("Sub%d" % i, "Visibility", "Hidden")
    print("validate:", WS.validate(w))


HUDLAYOUT_JOBS = [hud_layout, CMP(HUD)]


# ----------------------------------------------------------------------------- HUD logic
HUD_JOBS = [
    EG(HUD, """(event UserInterface|EventTick (MyGeometry InDeltaTime)
  (CallFunction|UpdateSubs :Dt InDeltaTime)
  (CallFunction|RefreshBoss)
  (CallFunction|RefreshPlayer))"""),

    F(HUD, "Init", """(fn Init (P)
  (set! Player P)
  (set! TimeActor (Actor|GetActorOfClass :ActorClass "%s")))""" % TOD_C),

    F(HUD, "RefreshClock", """(fn RefreshClock ()
  (bind tod (Utilities|Casting|CastToBP_TimeOfDay :Object @TimeActor)
    (:then
      (Widget|SetText(Text) :self @WBP_HUD:ClockText :InText (Utilities|Text|ToText(String) (Class|BPTimeOfDay|GetClockText :self tod))))
    (:CastFailed)))"""),

    F(HUD, "RefreshPlayer", """(fn RefreshPlayer ()
  (CallFunction|RefreshClock)
  (bind p (Utilities|Casting|CastToBP_Player :Object @Player)
    (:then
      (bind hp (Class|BPHMCharacter|GetHP :self p))
      (Widget|SetText(Text) :self @WBP_HUD:GoldText :InText (Utilities|Text|ToText(String)
          (Utilities|String|Append "Gold  " (Utilities|String|ToString(Integer) (Class|BPPlayer|GetGold :self p)))))
      (Progress|SetPercent :self @WBP_HUD:HPBar :InPercent (Class|BPHMCharacter|HPRatio :self p))
      (Widget|SetText(Text) :self @WBP_HUD:HPText :InText (Utilities|Text|ToText(String)
          (Utilities|String|Append "HP " (Utilities|String|ToString(Integer) (Math|Float|Round hp)))))
      (bind c (Class|BPPlayer|GetRookCmd :self p))
      (Widget|SetText(Text) :self @WBP_HUD:RookText :InText (Utilities|Text|ToText(String)
          (Utilities|String|Append "Rook: " (select (== c 0) "FOLLOW" (select (== c 1) "STAY" "ATTACK MY TARGET")))))
      (Widget|SetText(Text) :self @WBP_HUD:PromptText :InText (Class|BPPlayer|GetPromptMsg :self p)))
    (:CastFailed)))"""),

    F(HUD, "RefreshBoss", """(fn RefreshBoss ()
  (bind b (Utilities|Casting|CastToBP_HMCharacter :Object @Boss)
    (:then
      (if (Class|BPHMCharacter|IsAlive :self b)
        (Widget|SetVisibility :self @WBP_HUD:BossBox :InVisibility "HitTestInvisible")
        (Progress|SetPercent :self @WBP_HUD:BossBar :InPercent (Class|BPHMCharacter|HPRatio :self b))
        (Widget|SetText(Text) :self @WBP_HUD:BossState :InText (Utilities|Text|ToText(String) (Class|BPHMCharacter|BossStatus :self b)))
        (else
          (Widget|SetVisibility :self @WBP_HUD:BossBox :InVisibility "Collapsed"))))
    (:CastFailed
      (Widget|SetVisibility :self @WBP_HUD:BossBox :InVisibility "Collapsed"))))"""),

    F(HUD, "SetBoss", """(fn SetBoss (B)
  (set! Boss B)
  (CallFunction|PlaceMarks))"""),

    F(HUD, "PlaceMarks", """(fn PlaceMarks ()
  (Widget|Transform|SetRenderTranslation :self @WBP_HUD:BossMark2
     :Translation (Math|Vector2D|MakeVector2D :X (- (* %.1f T.BossPhase2Pct) 2.0) :Y 0.0))
  (Widget|Transform|SetRenderTranslation :self @WBP_HUD:BossMark3
     :Translation (Math|Vector2D|MakeVector2D :X (- (* %.1f T.BossPhase3Pct) 2.0) :Y 0.0)))""" % (BOSS_W, BOSS_W)),

    F(HUD, "ShowBlur", """(fn ShowBlur (Seconds)
  (set! BlurT Seconds)
  (Class|BackgroundBlur|SetBlurStrength :self @WBP_HUD:ScreenBlur :BlurStrength T.BossShiftBlurStrength)
  (Widget|SetVisibility :self @WBP_HUD:ScreenBlur :InVisibility "HitTestInvisible"))"""),

    F(HUD, "ShowNote", """(fn ShowNote (Msg Seconds)
  (Widget|SetText(Text) :self @WBP_HUD:NoteText :InText Msg)
  (Widget|SetVisibility :self @WBP_HUD:NoteText :InVisibility "HitTestInvisible")
  (set! NoteT Seconds))"""),

    F(HUD, "ShowToast", """(fn ShowToast (Msg Seconds)
  (Widget|SetText(Text) :self @WBP_HUD:ToastText :InText Msg)
  (Widget|SetVisibility :self @WBP_HUD:ToastText :InVisibility "HitTestInvisible")
  (set! ToastT Seconds))"""),

    F(HUD, "PushSubtitle", """(fn PushSubtitle (Speaker Color Line Opacity)
  (if (>= (Utilities|Array|Length @QName) 6)
    (Utilities|Array|RemoveIndex @QName 0)
    (Utilities|Array|RemoveIndex @QLine 0)
    (Utilities|Array|RemoveIndex @QColor 0)
    (Utilities|Array|RemoveIndex @QOp 0))
  (Utilities|Array|Add @QName Speaker)
  (Utilities|Array|Add @QLine Line)
  (Utilities|Array|Add @QColor Color)
  (Utilities|Array|Add @QOp Opacity))"""),

    F(HUD, "ShowSlot", """(fn ShowSlot (Index Speaker Line Color Opacity Time)
  (bind sc (Utilities|Struct|MakeSlateColor :SpecifiedColor Color))
  (bind nm (Utilities|Text|ToText(String) (Utilities|String|Append (Utilities|String|ToString(Text) Speaker) ":  ")))
  (if (== Index 0)
    (Widget|SetText(Text) :self @WBP_HUD:Sub0Name :InText nm)
    (Class|Text|SetColorandOpacity :self @WBP_HUD:Sub0Name :ColorAndOpacity sc)
    (Widget|SetText(Text) :self @WBP_HUD:Sub0Line :InText Line)
    (Widget|SetRenderOpacity :self @WBP_HUD:Sub0 :InOpacity Opacity)
    (Widget|SetVisibility :self @WBP_HUD:Sub0 :InVisibility "HitTestInvisible")
    (set! S0N Speaker)
    (set! S0L Line)
    (set! S0C Color)
    (set! S0O Opacity)
    (set! T0 Time)
    (else
      (Widget|SetText(Text) :self @WBP_HUD:Sub1Name :InText nm)
      (Class|Text|SetColorandOpacity :self @WBP_HUD:Sub1Name :ColorAndOpacity sc)
      (Widget|SetText(Text) :self @WBP_HUD:Sub1Line :InText Line)
      (Widget|SetRenderOpacity :self @WBP_HUD:Sub1 :InOpacity Opacity)
      (Widget|SetVisibility :self @WBP_HUD:Sub1 :InVisibility "HitTestInvisible")
      (set! S1N Speaker)
      (set! S1L Line)
      (set! S1C Color)
      (set! S1O Opacity)
      (set! T1 Time))))"""),

    F(HUD, "PopInto", """(fn PopInto (Index)
  (CallFunction|ShowSlot :Index Index
     :Speaker (Utilities|Array|Get(acopy) @QName 0) :Line (Utilities|Array|Get(acopy) @QLine 0)
     :Color (Utilities|Array|Get(acopy) @QColor 0) :Opacity (Utilities|Array|Get(acopy) @QOp 0)
     :Time T.SubLineDuration)
  (Utilities|Array|RemoveIndex @QName 0)
  (Utilities|Array|RemoveIndex @QLine 0)
  (Utilities|Array|RemoveIndex @QColor 0)
  (Utilities|Array|RemoveIndex @QOp 0))"""),

    F(HUD, "UpdateSubs", """(fn UpdateSubs (Dt)
  (set! T0 (- @T0 Dt))
  (set! T1 (- @T1 Dt))
  (set! ToastT (- @ToastT Dt))
  (if (<= @ToastT 0.0)
    (Widget|SetVisibility :self @WBP_HUD:ToastText :InVisibility "Hidden"))
  (if (> @BlurT 0.0)
    (set! BlurT (- @BlurT Dt))
    (Class|BackgroundBlur|SetBlurStrength :self @WBP_HUD:ScreenBlur
       :BlurStrength (* T.BossShiftBlurStrength (Math|Float|Clamp(Float) (/ @BlurT 0.8) 0.0 1.0)))
    (if (<= @BlurT 0.0)
      (Widget|SetVisibility :self @WBP_HUD:ScreenBlur :InVisibility "Collapsed")))
  (set! NoteT (- @NoteT Dt))
  (if (<= @NoteT 0.0)
    (Widget|SetVisibility :self @WBP_HUD:NoteText :InVisibility "Hidden"))
  (if (and (<= @T0 0.0) (> @T1 0.0))
    (CallFunction|ShowSlot :Index 0 :Speaker @S1N :Line @S1L :Color @S1C :Opacity @S1O :Time @T1)
    (set! T1 0.0))
  (if (and (<= @T0 0.0) (> (Utilities|Array|Length @QName) 0))
    (CallFunction|PopInto :Index 0))
  (if (and (<= @T1 0.0) (> (Utilities|Array|Length @QName) 0))
    (CallFunction|PopInto :Index 1))
  (if (<= @T0 0.0)
    (Widget|SetVisibility :self @WBP_HUD:Sub0 :InVisibility "Hidden"))
  (if (<= @T1 0.0)
    (Widget|SetVisibility :self @WBP_HUD:Sub1 :InVisibility "Hidden")))"""),
    CMP(HUD),
]


# ----------------------------------------------------------------------------- time skip (debug key T)
TOD_JOBS = [
    F(TOD, "SkipHours", """(fn SkipHours (H)
  (set! Hours (+ @Hours H))
  (if (>= @Hours 24.0)
    (set! Hours (- @Hours 24.0))
    (set! Day (+ @Day 1))))"""),
    CMP(TOD),
]

STEPS = {"sigs": SIGS, "barker": BARKER_JOBS, "char": CHAR_JOBS, "player": PLAYER_JOBS, "glue": GLUE_JOBS,
         "proj": PROJ_JOBS, "gm": GM_JOBS, "hudlayout": HUDLAYOUT_JOBS, "hud": HUD_JOBS, "tod": TOD_JOBS}

hmlib.run_steps(STEPS, list(globals().get("HM_STEPS") or []))
