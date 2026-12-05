"""Layer 1 - data: gameplay tags, enums, structs, icons, PDA_AITuning + DA_AITuning, DT_Barks, DT_Items.
Run inside the editor (VibeUE execute_python_code). Idempotent: existing assets are kept and refilled.
"""
import importlib
import json
import sys

AGENT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
PROJECT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere"
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)
import unreal  # noqa: E402
import hmlib  # noqa: E402
import hm_data  # noqa: E402
importlib.reload(hmlib)
importlib.reload(hm_data)

ESS = unreal.EnumStructService
D = hm_data.DATA


def tags():
    missing = [t for t in hm_data.TAGS if not unreal.GameplayTagService.has_tag(t)]
    if missing:
        r = unreal.GameplayTagService.add_tags(missing, "Hollowmere AI", "DefaultGameplayTags.ini")
        print("TAGS added", len(r.tags_modified), "ok" if r.success else r.error_message)
    print("TAGS present:", sum(1 for t in hm_data.TAGS if unreal.GameplayTagService.has_tag(t)), "/", len(hm_data.TAGS))


def enums():
    for name, values in hm_data.ENUMS.items():
        path = "{}/{}".format(D, name)
        if not hmlib.exists(path):
            p = ESS.create_enum(D, name)
            print("ENUM created", p)
        have = list(ESS.get_enum_values(hmlib.objpath(path)) or [])
        for v in values:
            if v not in have:
                ESS.add_enum_value(hmlib.objpath(path), v, v)
        print("ENUM", name, list(ESS.get_enum_values(hmlib.objpath(path))))
        hmlib.save(path)


def structs():
    for name, props in hm_data.STRUCTS.items():
        path = "{}/{}".format(D, name)
        if not hmlib.exists(path):
            print("STRUCT created", ESS.create_struct(D, name))
        info = ESS.get_struct_info(hmlib.objpath(path))
        have = {p.name for p in info.properties} if info else set()
        for pname, ptype, pdef in props:
            if pname not in have:
                ok = ESS.add_struct_property(hmlib.objpath(path), pname, ptype, pdef)
                if not ok:
                    print("  !! struct prop failed", name, pname, ptype)
        info = ESS.get_struct_info(hmlib.objpath(path))
        print("STRUCT", name, [(p.name, p.type) for p in info.properties])
        hmlib.save(path)


def icons():
    tasks = []
    for _r, _n, icon, *_rest in hm_data.ITEMS:
        if hmlib.exists("{}/{}".format(hm_data.ICONS, icon)):
            continue
        t = unreal.AssetImportTask()
        t.set_editor_property("filename", "{}\\Art\\Icons\\{}.png".format(PROJECT_DIR, icon))
        t.set_editor_property("destination_path", hm_data.ICONS)
        t.set_editor_property("automated", True)
        t.set_editor_property("replace_existing", True)
        t.set_editor_property("save", False)
        tasks.append(t)
    if tasks:
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    for _r, _n, icon, *_rest in hm_data.ITEMS:
        p = "{}/{}".format(hm_data.ICONS, icon)
        tex = hmlib.load(p)
        if tex is None:
            print("  !! icon missing", p)
            continue
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_EDITOR_ICON)
        tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
        tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
        hmlib.save(p)
    print("ICONS ok:", sum(1 for it in hm_data.ITEMS if hmlib.exists("{}/{}".format(hm_data.ICONS, it[2]))))


def tuning():
    pda = D + "/PDA_AITuning"
    hmlib.create_bp(pda, "/Script/Engine.PrimaryDataAsset")
    for cat, name, typ, val in hm_data.TUNING:
        t = "float" if typ == "float" else "int"
        default = "{:.4f}".format(float(val)) if typ == "float" else str(int(val))
        hmlib.var(pda, name, t, default, editable=True, category=cat)
    hmlib.compile_bp(pda, quiet=True)
    cls = hmlib.load(pda).generated_class()
    da_path = D + "/DA_AITuning"
    if not hmlib.exists(da_path):
        f = unreal.DataAssetFactory()
        f.set_editor_property("data_asset_class", cls)
        a = unreal.AssetToolsHelpers.get_asset_tools().create_asset("DA_AITuning", D, None, f)
        print("DA created:", a)
    da = hmlib.load(da_path)
    bad = []
    for cat, name, typ, val in hm_data.TUNING:
        try:
            da.set_editor_property(name, float(val) if typ == "float" else int(val))
            got = da.get_editor_property(name)
            if abs(float(got) - float(val)) > 1e-4:
                bad.append((name, got, val))
        except Exception as e:  # noqa
            bad.append((name, "ERR", str(e)[:80]))
    unreal.EditorAssetLibrary.save_loaded_asset(da, False)
    print("DA_AITuning fields:", len(hm_data.TUNING), "mismatch:", bad[:8])


def table(name, struct_name, rows):
    path = "{}/{}".format(D, name)
    st = unreal.load_object(None, hmlib.objpath("{}/{}".format(D, struct_name)))
    if not hmlib.exists(path):
        f = unreal.DataTableFactory()
        f.set_editor_property("struct", st)
        unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, D, unreal.DataTable, f)
    dt = hmlib.load(path)
    ok = unreal.DataTableFunctionLibrary.fill_data_table_from_json_string(dt, json.dumps(rows), st)
    hmlib.save(path)
    names = unreal.DataTableFunctionLibrary.get_data_table_row_names(dt)
    print("DT", name, "fill ok" if ok else "FILL FAILED", "rows:", len(names))
    return dt


def tables():
    dt = table("DT_Barks", "F_Bark", hm_data.bark_rows())
    col = unreal.DataTableFunctionLibrary.get_data_table_column_as_string(dt, "Event")
    print("  Event column sample:", list(col)[:3])
    dt = table("DT_Items", "F_ShopItem", hm_data.item_rows())
    print("  Icon column sample:", list(unreal.DataTableFunctionLibrary.get_data_table_column_as_string(dt, "Icon"))[:2])
    print("  Locked column:", list(unreal.DataTableFunctionLibrary.get_data_table_column_as_string(dt, "Locked")))


STEPS = {"tags": tags, "enums": enums, "structs": structs, "icons": icons, "tuning": tuning, "tables": tables}


def main():
    """HM_STEPS picks steps (e.g. ["tuning"] after new DA_AITuning fields); empty = everything in order."""
    hmlib.ensure_dirs(D, hm_data.ICONS)
    for s in (globals().get("HM_STEPS") or list(STEPS)):
        STEPS[s]()


main()
