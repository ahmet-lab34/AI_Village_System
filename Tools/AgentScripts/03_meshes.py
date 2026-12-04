"""Layer 2b - import the generated OBJ meshes, assign materials, set collision. Run inside the editor."""
import importlib
import sys

AGENT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
PROJECT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere"
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)
import unreal  # noqa: E402
import hmlib  # noqa: E402
importlib.reload(hmlib)

DST = "/Game/Hollowmere/Meshes"
MATS = {"Trunk": "/Game/Hollowmere/Materials/MI_Wood", "Leaves": "/Game/Hollowmere/Materials/MI_LeafDark",
        "Rock": "/Game/Hollowmere/Materials/MI_Stone"}
LEAF = {"SM_Oak": "/Game/Hollowmere/Materials/MI_Leaf", "SM_Bush": "/Game/Hollowmere/Materials/MI_Leaf"}


def main():
    hmlib.ensure_dirs(DST)
    tasks = []
    for n in ("SM_Pine", "SM_Oak", "SM_Bush", "SM_Rock"):
        if hmlib.exists("{}/{}".format(DST, n)):
            continue
        t = unreal.AssetImportTask()
        t.set_editor_property("filename", r"{}\Art\Meshes\{}.obj".format(PROJECT_DIR, n))
        t.set_editor_property("destination_path", DST)
        t.set_editor_property("destination_name", n)
        t.set_editor_property("automated", True)
        t.set_editor_property("replace_existing", True)
        t.set_editor_property("save", False)
        tasks.append(t)
    if tasks:
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
        for t in tasks:
            print("imported:", [str(p) for p in t.get_editor_property("imported_object_paths")])
    for n in ("SM_Pine", "SM_Oak", "SM_Bush", "SM_Rock"):
        p = "{}/{}".format(DST, n)
        m = hmlib.load(p)
        if not isinstance(m, unreal.StaticMesh):
            print("  !! not a static mesh:", p, m)
            continue
        mats = m.get_editor_property("static_materials")
        for i, sm in enumerate(mats):
            slot = str(sm.get_editor_property("material_slot_name"))
            key = "Leaves" if "Leaves" in slot else ("Trunk" if "Trunk" in slot else "Rock")
            path = LEAF.get(n, MATS[key]) if key == "Leaves" else MATS[key]
            m.set_material(i, hmlib.load(path))
        bs = m.get_editor_property("body_setup")
        if bs:
            bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
        b = m.get_bounding_box()
        print(n, "slots", [str(s.get_editor_property("material_slot_name")) for s in m.get_editor_property("static_materials")],
              "bounds min", b.min, "max", b.max)
        hmlib.save(p)
    # remove any material assets the importer created next to the meshes
    for a in unreal.EditorAssetLibrary.list_assets(DST, False, False):
        o = unreal.EditorAssetLibrary.find_asset_data(a)
        if str(o.asset_class_path.asset_name) in ("Material", "MaterialInstanceConstant"):
            print("  extra importer material:", a)


main()
