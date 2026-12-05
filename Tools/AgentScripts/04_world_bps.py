"""Layer 2c - world Blueprints: NavArea_Road, NQF_PreferRoad, BP_RoadSegment, BP_NoStandZone, BP_Lamp, BP_HideBush,
BP_TimeOfDay.
Graphs are written with the engine graph DSL (dsl.py). Run inside the editor; idempotent."""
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

BS = unreal.BlueprintService
W = "/Game/Hollowmere/World"
CORE = "/Game/Hollowmere/Core"
MAT = "/Game/Hollowmere/Materials"


def write(bp, graph_name, code):
    err = dsl.write(bp, graph_name, code)
    print("DSL", bp.rsplit("/", 1)[-1], graph_name, "->", "ok" if err is None else err)


def nav_area():
    bp = W + "/NavArea_Road"
    hmlib.create_bp(bp, "/Script/NavigationSystem.NavArea")
    hmlib.set_cdo(bp, "DefaultCost", "0.5")
    hmlib.set_cdo(bp, "DrawColor", "(B=40,G=110,R=170,A=255)")
    hmlib.compile_bp(bp, quiet=True)
    print("NavArea_Road DefaultCost =", BS.get_property(bp, "DefaultCost"))


def prefer_road_filter():
    """NQF_PreferRoad: grass (NavArea_Default) costs NavOffRoadCost per metre, roads NavRoadCost, so villagers,
    Mira and Rook take the road unless the detour is more than NavOffRoadCost times longer. Both costs are >= 1,
    which keeps the A* heuristic admissible (NavArea_Road's own 0.5 is below 1, so on its own it did little)."""
    import hm_data
    importlib.reload(hm_data)
    t = {n: v for _c, n, _t, v in hm_data.TUNING}
    bp = W + "/NQF_PreferRoad"
    hmlib.create_bp(bp, "/Script/NavigationSystem.NavigationQueryFilter")
    areas = ("((AreaClass=\"/Script/NavigationSystem.NavArea_Default\",bOverrideTravelCost=True,TravelCostOverride={off}),"
             "(AreaClass=\"{w}/NavArea_Road.NavArea_Road_C\",bOverrideTravelCost=True,TravelCostOverride={on}))").format(
        off=float(t["NavOffRoadCost"]), on=float(t["NavRoadCost"]), w=W)
    hmlib.set_cdo(bp, "Areas", areas)
    hmlib.compile_bp(bp, quiet=True)
    cdo = unreal.get_default_object(hmlib.resolve_class(bp + ".NQF_PreferRoad_C"))
    print("NQF_PreferRoad areas:", [(str(a.get_editor_property("area_class").get_name()),
                                     a.get_editor_property("travel_cost_override")) for a in cdo.get_editor_property("areas")])
    hmlib.save(bp)


def road_segment():
    bp = W + "/BP_RoadSegment"
    hmlib.create_bp(bp, "/Script/Engine.Actor")
    hmlib.comp(bp, "StaticMeshComponent", "Mesh")
    hmlib.cprop(bp, "Mesh", "StaticMesh", "/Engine/BasicShapes/Cube.Cube")
    hmlib.cprop(bp, "Mesh", "OverrideMaterials", "({}/MI_Road.MI_Road)".format(MAT))
    hmlib.comp(bp, "NavModifierComponent", "NavMod")
    hmlib.cprop(bp, "NavMod", "AreaClass", "{}/NavArea_Road.NavArea_Road_C".format(W))
    hmlib.compile_bp(bp, quiet=True)
    print("RoadSegment AreaClass:", BS.get_component_property(bp, "NavMod", "AreaClass"))


def no_stand():
    bp = W + "/BP_NoStandZone"
    hmlib.create_bp(bp, "/Script/Engine.Actor")
    hmlib.comp(bp, "BoxComponent", "Zone")
    hmlib.cprop(bp, "Zone", "BoxExtent", "(X=120.0,Y=120.0,Z=100.0)")
    hmlib.cprop(bp, "Zone", "ShapeColor", "(R=255,G=60,B=60,A=255)")
    hmlib.cprop(bp, "Zone", "bHiddenInGame", "True")
    hmlib.collision(bp, "Zone", "NoCollision")
    hmlib.compile_bp(bp, quiet=True)


def lamp():
    bp = W + "/BP_Lamp"
    hmlib.create_bp(bp, "/Script/Engine.Actor")
    # Plain scene root. The post used to be the first component, so it became the root: its 3x height scale
    # stretched the head and the light and lifted them to 9 m - the "thin object in the sky" (debug.md).
    hmlib.comp(bp, "SceneComponent", "Root")
    hmlib.comp(bp, "StaticMeshComponent", "Post")
    hmlib.cprop(bp, "Post", "StaticMesh", "/Engine/BasicShapes/Cylinder.Cylinder")
    hmlib.cprop(bp, "Post", "RelativeLocation", "(X=0,Y=0,Z=150)")
    hmlib.cprop(bp, "Post", "RelativeScale3D", "(X=0.15,Y=0.15,Z=3.0)")
    hmlib.cprop(bp, "Post", "OverrideMaterials", "({}/MI_Wood.MI_Wood)".format(MAT))
    hmlib.comp(bp, "StaticMeshComponent", "Head")
    hmlib.cprop(bp, "Head", "StaticMesh", "/Engine/BasicShapes/Sphere.Sphere")
    hmlib.cprop(bp, "Head", "RelativeLocation", "(X=0,Y=0,Z=310)")
    hmlib.cprop(bp, "Head", "RelativeScale3D", "(X=0.35,Y=0.35,Z=0.35)")
    hmlib.cprop(bp, "Head", "OverrideMaterials", "({}/MI_Lamp.MI_Lamp)".format(MAT))
    hmlib.collision(bp, "Head", "NoCollision")
    hmlib.comp(bp, "PointLightComponent", "Light")
    hmlib.cprop(bp, "Light", "RelativeLocation", "(X=0,Y=0,Z=300)")
    hmlib.cprop(bp, "Light", "Intensity", "8000.0")
    hmlib.cprop(bp, "Light", "AttenuationRadius", "1400.0")
    hmlib.cprop(bp, "Light", "LightColor", "(B=120,G=190,R=255,A=255)")
    hmlib.cprop(bp, "Light", "CastShadows", "False")
    hmlib.cprop(bp, "Light", "bVisible", "False")
    hmlib.BS.set_root_component(bp, "Root")
    for c in ("Post", "Head", "Light"):
        hmlib.BS.reparent_component(bp, c, "Root")
    print("lamp hierarchy:", [(c.component_name, c.attach_parent) for c in hmlib.BS.get_component_hierarchy(bp)])
    hmlib.func(bp, "SetOn", inputs=[("On", "bool")], strict=True)
    hmlib.compile_bp(bp, quiet=True)
    write(bp, "SetOn", """(fn SetOn (On)
  (Rendering|SetVisibility :self @Light :bNewVisibility On))""")
    hmlib.compile_bp(bp)


def hide_bush():
    """BP_HideBush: a big bush the player can walk into. Its invisible Cover box blocks only the Visibility trace
    channel, which AI sight uses, so a bandit outside the bush cannot see a player inside it. Pawns overlap it and
    walk through; it does not touch the navmesh. A bandit that walks into the bush sees the player (the trace then
    starts inside the box), and one that watched the player go in keeps seeing them for the first 4 m
    (BanditAutoSeeRange), so the bush hides you only if they did not see you get in."""
    bp = W + "/BP_HideBush"
    hmlib.create_bp(bp, "/Script/Engine.Actor")
    hmlib.comp(bp, "SceneComponent", "Root")
    hmlib.comp(bp, "StaticMeshComponent", "Leaves")
    hmlib.cprop(bp, "Leaves", "StaticMesh", "/Game/Hollowmere/Meshes/SM_Bush.SM_Bush")
    hmlib.cprop(bp, "Leaves", "RelativeScale3D", "(X=1.25,Y=1.35,Z=1.6)")
    hmlib.cprop(bp, "Leaves", "bCanEverAffectNavigation", "False")
    hmlib.collision(bp, "Leaves", "NoCollision")
    hmlib.comp(bp, "BoxComponent", "Cover")
    hmlib.cprop(bp, "Cover", "BoxExtent", "(X=140.0,Y=125.0,Z=100.0)")
    hmlib.cprop(bp, "Cover", "RelativeLocation", "(X=10,Y=10,Z=100)")
    hmlib.cprop(bp, "Cover", "bHiddenInGame", "True")
    hmlib.cprop(bp, "Cover", "ShapeColor", "(R=40,G=200,B=60,A=255)")
    hmlib.cprop(bp, "Cover", "bCanEverAffectNavigation", "False")
    hmlib.BS.set_root_component(bp, "Root")
    for c in ("Leaves", "Cover"):
        hmlib.BS.reparent_component(bp, c, "Root")
    hmlib.var(bp, "bPlayerIn", "bool", "false")
    hmlib.func(bp, "Check")
    hmlib.func(bp, "HasPlayer", (), [("In", "bool")], strict=True)
    hmlib.compile_bp(bp, quiet=True)
    hmlib.wipe(bp, "EventGraph", keep=())
    # collision is set at BeginPlay, not in the template: placed instances keep old component values (debug.md)
    write(bp, "EventGraph", """(event EventBeginPlay
  (Collision|SetCollisionEnabled :self @Cover :NewType "QueryOnly")
  (Collision|SetCollisionResponsetoAllChannels :self @Cover :NewResponse "ECR_Ignore")
  (Collision|SetCollisionResponsetoChannel :self @Cover :Channel "ECC_Visibility" :NewResponse "ECR_Block")
  (Collision|SetCollisionResponsetoChannel :self @Cover :Channel "ECC_Pawn" :NewResponse "ECR_Overlap")
  (Utilities|Time|SetTimerbyFunctionName :Object self :FunctionName "Check" :Time 0.2 :bLooping true))""")
    hmlib.wipe(bp, "Check")
    # every 0.2 s: is the player inside? (only Cover can overlap: Leaves has no collision) While inside, keep the HUD note up
    write(bp, "Check", """(fn Check ()
  (bind pp (Game|GetPlayerPawn :PlayerIndex 0))
  (bind inside (Collision|IsOverlappingActor :self self :Other pp))
  (set! bPlayerIn inside)
  (if (not inside)
    (return))
  (bind pl (Utilities|Casting|CastToBP_Player :Object pp)
    (:then
      (Class|BPPlayer|Note :self pl :Msg "Hidden in the bush" :Seconds 0.5))
    (:CastFailed)))""")
    hmlib.wipe(bp, "HasPlayer")
    # read by the bandits (AIC_Bandit.PlayerInBush)
    write(bp, "HasPlayer", """(fn HasPlayer ()
  (return @bPlayerIn))""")
    hmlib.compile_bp(bp)
    hmlib.save(bp)


def time_of_day():
    bp = CORE + "/BP_TimeOfDay"
    hmlib.create_bp(bp, "/Script/Engine.Actor")
    hmlib.var(bp, "Tuning", "PDA_AITuning_C", "/Game/Hollowmere/Data/DA_AITuning.DA_AITuning")
    hmlib.var(bp, "Hours", "float", "7.5")
    hmlib.var(bp, "Day", "int", "1")
    hmlib.var(bp, "LastHour", "int", "-1")
    hmlib.var(bp, "DayLength", "float", "720.0")
    hmlib.var(bp, "SunActor", "DirectionalLight", editable=True)
    hmlib.var(bp, "MoonActor", "DirectionalLight", editable=True)
    hmlib.wipe(bp, "EventGraph")
    hmlib.dispatcher(bp, "OnHourChanged", [("Hour", "int")])
    for f, ins, outs in (("UpdateSky", (), ()), ("UpdateLamps", (), ()), ("IsNight", (), (("Night", "bool"),)),
                         ("GetClockText", (), (("Clock", "string"),)), ("GetHour", (), (("Hour", "float"),))):
        hmlib.func(bp, f, ins, outs, strict=True)
    if BS.function_exists(bp, "TestFlow"):
        dsl._x("remove_function_graph", {"blueprint": dsl.bpref(bp), "graph_name": "TestFlow"})
    hmlib.compile_bp(bp, quiet=True)

    write(bp, "UpdateSky", """(fn UpdateSky ()
  (bind elev (* (- @Hours 6.0) 15.0))
  (bind s (Math|Trig|Sin(Degrees) elev))
  (Transformation|SetActorRotation :self @SunActor
     :NewRotation (Math|Rotator|MakeRotator :Roll 0.0 :Pitch (- elev) :Yaw 205.0))
  (Transformation|SetActorRotation :self @MoonActor
     :NewRotation (Math|Rotator|MakeRotator :Roll 0.0 :Pitch (- 180.0 elev) :Yaw 205.0))
  (Rendering|Components|Light|SetIntensity :self (Class|Light|GetLightComponent :self @SunActor)
     :NewIntensity (* 10.0 (Math|Float|Clamp(Float) (* s 4.0) 0.0 1.0)))
  (Rendering|Components|Light|SetIntensity :self (Class|Light|GetLightComponent :self @MoonActor)
     :NewIntensity (* 0.6 (Math|Float|Clamp(Float) (* s -4.0) 0.0 1.0))))""")

    write(bp, "IsNight", """(fn IsNight ()
  (return (or (>= @Hours T.NightStartHour) (< @Hours T.NightEndHour))))""")

    write(bp, "GetHour", """(fn GetHour ()
  (return @Hours))""")

    write(bp, "GetClockText", """(fn GetClockText ()
  (bind hh (Math|Float|Floor @Hours))
  (bind mm (Math|Float|Floor (* (- @Hours hh) 60.0)))
  (bind hs (Utilities|String|ToString(Text) (Utilities|Text|ToText(Integer) hh :MinimumIntegralDigits 2)))
  (bind ms (Utilities|String|ToString(Text) (Utilities|Text|ToText(Integer) mm :MinimumIntegralDigits 2)))
  (return (Utilities|String|Append
            (Utilities|String|Append "Day " (Utilities|String|ToString(Integer) @Day))
            (Utilities|String|Append (Utilities|String|Append "   " hs) (Utilities|String|Append ":" ms)))))""")

    write(bp, "UpdateLamps", """(fn UpdateLamps ()
  (bind night (CallFunction|IsNight))
  (bind lamps (Actor|GetAllActorsOfClass :ActorClass "/Game/Hollowmere/World/BP_Lamp.BP_Lamp_C"))
  (for lamp lamps
    (Class|BPLamp|SetOn :self lamp :On night)))""")

    hmlib.wipe(bp, "EventGraph")
    write(bp, "EventGraph", """(event EventBeginPlay
  (set! Hours T.StartHour)
  (set! DayLength T.DayLengthSeconds)
  (set! LastHour (Math|Float|Floor @Hours))
  (CallFunction|UpdateSky)
  (CallFunction|UpdateLamps))

(event EventTick (DeltaSeconds)
  (set! Hours (+ @Hours (/ (* DeltaSeconds 24.0) @DayLength)))
  (if (>= @Hours 24.0)
    (set! Hours (- @Hours 24.0))
    (set! Day (+ @Day 1)))
  (bind h (Math|Float|Floor @Hours))
  (if (!= h @LastHour)
    (set! LastHour h)
    (Default|CallOnHourChanged :Hour h)
    (CallFunction|UpdateLamps))
  (CallFunction|UpdateSky))""")
    hmlib.compile_bp(bp)


STEPS = {"nav": nav_area, "filter": prefer_road_filter, "road": road_segment, "nostand": no_stand, "lamp": lamp, "hidebush": hide_bush,
         "tod": time_of_day}


def main():
    hmlib.ensure_dirs(W, CORE)
    for s in (globals().get("HM_STEPS") or list(STEPS)):
        STEPS[s]()


main()
