"""Find impure nodes that never run.

Why: the graph DSL wires an impure call (a node with exec pins) into the exec chain only when it is a
statement or the direct value of a (bind ...). Nested inside an operator - (and (IsAlive o) x) - the node
is created and its output is used, but its exec input stays unconnected, so it never runs and hands out
its default value (false / 0 / None). Blueprint compiles this without a warning.

Check: a node with an exec INPUT pin that has no connection, while one of its data OUTPUT pins is
connected. Run inside the editor (mcp.py drive), not during PIE: HM_STEPS = asset paths or folders.
"""
import sys
import time

import unreal

AG = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
if AG not in sys.path:
    sys.path.insert(0, AG)
import importlib  # noqa: E402
import dsl  # noqa: E402
importlib.reload(dsl)


def blueprints(roots):
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    out = []
    for r in roots:
        if unreal.EditorAssetLibrary.does_asset_exist(dsl.objpath(r)):
            out.append(r)
            continue
        for a in reg.get_assets_by_path(r, recursive=True):
            cls = str(a.asset_class_path.asset_name) if hasattr(a, "asset_class_path") else str(a.asset_class)
            if cls in ("Blueprint", "WidgetBlueprint"):
                out.append(str(a.package_name))
    return sorted(set(out))


def _val(r):
    return r.get("returnValue", r) if isinstance(r, dict) else r


def nodes(graph_ref):
    found = _val(dsl._x("find_nodes", {"graph": graph_ref, "title": ""})) or []
    refs = [n if isinstance(n, dict) else {"refPath": n} for n in found]
    return _val(dsl._x("get_node_infos", {"nodes": refs})) if refs else []


def is_exec(p):
    return str(p.get("type_id", "")).lower() == "exec"


def audit(bp):
    found = []
    for g in dsl.graphs(bp):
        for n in nodes({"refPath": g}) or []:
            ins = n.get("input_pins", [])
            outs = n.get("output_pins", [])
            exec_in = [p for p in ins if is_exec(p)]
            if not exec_in or any(p.get("connected_pins") for p in exec_in):
                continue
            if any(p.get("connected_pins") for p in outs if not is_exec(p)):
                title = n.get("title") or n.get("node_title") or n.get("type_id") or "?"
                found.append((g.rsplit(":", 1)[-1], title))
    return found


def main():
    """First call: roots. drive passes back 'bp:<path>' items to resume after the time budget."""
    start = time.time()
    items = list(HM_STEPS) or ["/Game/Hollowmere"]
    resumed = [i[3:] for i in items if i.startswith("bp:")]
    bps = resumed or blueprints(items)
    if not resumed:
        print("blueprints:", len(bps))
    while bps:
        if time.time() - start > 14.0:
            print("CONTINUE " + " ".join("bp:" + b for b in bps))
            return
        bp = bps.pop(0)
        for gname, title in audit(bp):
            print("DEAD", bp.rsplit("/", 1)[-1], gname, title)
    print("audit finished")


main()
