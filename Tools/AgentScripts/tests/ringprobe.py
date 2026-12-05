"""PIE: print the Warden's telegraph components (visibility, scale). Used for debug.md 22."""
import sys  # noqa: E402
# The agent's MCP runner defines HM_STEPS; the editor's "py <file> <args>" command passes sys.argv instead.
HM_STEPS = globals().get("HM_STEPS") or sys.argv[1:]
import unreal
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
wd = list(unreal.GameplayStatics.get_all_actors_of_class(w, unreal.load_class(None, "/Game/Hollowmere/Characters/BP_Warden.BP_Warden_C")))[0]
for n in ("SlamRing", "ChargeLane"):
    c = wd.get_editor_property(n)
    print(n, "class", type(c).__name__, "visible", c.is_visible(), "hiddenInGame", c.get_editor_property("hidden_in_game"),
          "mesh", c.get_editor_property("static_mesh"), "mats", [m.get_name() if m else None for m in c.get_materials()],
          "rel", c.get_editor_property("relative_location"), "scale", c.get_editor_property("relative_scale3d"),
          "world", c.get_world_location(), "parent", c.get_attach_parent().get_name() if c.get_attach_parent() else None)
print("actor", wd.get_actor_location(), "hidden", wd.is_hidden_ed() if hasattr(wd, "is_hidden_ed") else "?")
if "show" in list(HM_STEPS):
    c = wd.get_editor_property("SlamRing")
    c.set_visibility(True)
    c.set_relative_scale3d(unreal.Vector(8, 8, 0.25))
    print("forced visible:", c.is_visible())
