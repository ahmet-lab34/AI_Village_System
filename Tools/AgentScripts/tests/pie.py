"""Start, stop or inspect Play In Editor. args: start | stop | state"""
import sys  # noqa: E402
# The agent's MCP runner defines HM_STEPS; the editor's "py <file> <args>" command passes sys.argv instead.
HM_STEPS = globals().get("HM_STEPS") or sys.argv[1:]
import unreal

WS = unreal.WidgetService


def pie_world():
    for w in unreal.EditorLevelLibrary.get_pie_worlds(False) if hasattr(unreal.EditorLevelLibrary, "get_pie_worlds") else []:
        return w
    try:
        return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
    except Exception:
        return None


def state():
    w = pie_world()
    print("pie running:", WS.is_pie_running(), "world:", w)
    if not w:
        return
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    pawn = pc.get_controlled_pawn() if pc else None
    print("pawn:", pawn.get_class().get_name() if pawn else None, pawn.get_actor_location() if pawn else "")
    if pawn:
        for n in ("HP", "MaxHP", "Gold", "bDead", "Team", "HUD", "TimeActor"):
            try:
                print("  ", n, "=", pawn.get_editor_property(n))
            except Exception as e:
                print("  ", n, "!!", e)
        mesh = pawn.get_editor_property("mesh")
        print("   anim:", mesh.get_anim_instance())
    gm = unreal.GameplayStatics.get_game_mode(w)
    print("game mode:", gm.get_class().get_name() if gm else None)


def main():
    for s in HM_STEPS:
        if s == "start":
            print("start:", WS.start_pie())
        elif s == "stop":
            print("stop:", WS.stop_pie())
        elif s == "state":
            state()


main()
