"""Layer 2a - materials + landscape for L_Hollowmere. Run inside the editor."""
import importlib
import sys

AGENT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
PROJECT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere"
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)
import unreal  # noqa: E402
import hmlib  # noqa: E402
importlib.reload(hmlib)

MAT = "/Game/Hollowmere/Materials"
COLORS = {
    "MI_Grass": (0.16, 0.30, 0.09), "MI_Road": (0.24, 0.17, 0.10), "MI_Water": (0.06, 0.22, 0.42),
    "MI_Wood": (0.40, 0.26, 0.13), "MI_Plaster": (0.78, 0.72, 0.60), "MI_Roof": (0.45, 0.13, 0.08),
    "MI_Stone": (0.42, 0.42, 0.44), "MI_DarkStone": (0.20, 0.20, 0.23), "MI_Leaf": (0.10, 0.26, 0.08),
    "MI_LeafDark": (0.05, 0.17, 0.07), "MI_Field": (0.55, 0.43, 0.16), "MI_Soil": (0.25, 0.17, 0.09),
    "MI_Tent": (0.55, 0.47, 0.33), "MI_Metal": (0.28, 0.28, 0.31), "MI_Lamp": (1.0, 0.78, 0.35),
    "MI_Cloth": (0.55, 0.12, 0.10), "MI_Gold": (0.85, 0.65, 0.15),
}
TINTS = {  # character body tints (M_Mannequin "Tint")
    "MI_Char_Player": (0.85, 0.85, 0.85), "MI_Char_Rook": (0.10, 0.30, 0.90),
    "MI_Char_Bandit": (0.18, 0.16, 0.14), "MI_Char_Warden": (0.25, 0.05, 0.30),
    "MI_Char_Villager": (0.60, 0.55, 0.45),
}


def mi(name, parent, param, rgb):
    path = "{}/{}".format(MAT, name)
    if not hmlib.exists(path):
        f = unreal.MaterialInstanceConstantFactoryNew()
        unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, MAT, unreal.MaterialInstanceConstant, f)
    m = hmlib.load(path)
    m.set_editor_property("parent", hmlib.load(parent))
    unreal.MaterialEditingLibrary.set_material_instance_vector_parameter_value(
        m, param, unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))
    if param == "Color":
        unreal.MaterialEditingLibrary.set_material_instance_scalar_parameter_value(m, "Roughness", 0.85)
    unreal.MaterialEditingLibrary.update_material_instance(m)
    hmlib.save(path)


def main():
    hmlib.ensure_dirs(MAT)
    for n, c in COLORS.items():
        mi(n, "/Engine/BasicShapes/BasicShapeMaterial", "Color", c)
    for n, c in TINTS.items():
        mi(n, "/MoverExamples/Characters/Mannequins/Materials/Instances/Manny/MI_Manny_01", "Tint", c)
    print("materials:", len(COLORS) + len(TINTS))

    LS = unreal.LandscapeService
    label = "Valley"
    if not LS.landscape_exists(label):
        r = LS.create_landscape(location=unreal.Vector(-50400, -50400, 0), rotation=unreal.Rotator(0, 0, 0),
                                scale=unreal.Vector(100, 100, 100), sections_per_component=2,
                                quads_per_section=63, component_count_x=8, component_count_y=8,
                                landscape_label=label)
        print("create landscape:", r.success, r.actor_label, r.error_message)
    hm = PROJECT_DIR + r"\Art\Terrain\H_Hollowmere_1009.png"
    print("dims:", LS.get_heightmap_dimensions(hm))
    ir = LS.import_heightmap(label, hm)
    print("import:", ir.success, getattr(ir, "resolution", ""), ir.error_message)
    info = LS.get_landscape_info(label)
    print("info:", info.actor_label, info.location if hasattr(info, "location") else "")
    # Grass colour. The change must be notified (ALWAYS), otherwise the landscape keeps its old
    # per-component material instances and still renders the default checkerboard.
    mode = unreal.PropertyAccessChangeNotifyMode.ALWAYS
    for a in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors():
        if isinstance(a, unreal.LandscapeProxy):
            a.set_editor_property("landscape_material", None, mode)
            a.set_editor_property("landscape_material", hmlib.load(MAT + "/MI_Grass"), mode)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()


main()
