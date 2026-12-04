"""Hollowmere agent helper library (runs INSIDE the Unreal Editor via VibeUE execute_python_code).

Rules (see debug.md #1): never keep UObject references in module globals — they survive in the
persistent interpreter and can block a map change ("World Memory Leaks" assertion).
"""
import json
import unreal

BS = unreal.BlueprintService
EAL = unreal.EditorAssetLibrary
ROOT = "/Game/Hollowmere"
TOOLS = "editor_toolset.toolsets.blueprint.BlueprintTools"


# ----------------------------------------------------------------------------- basics
def objpath(p):
    """'/Game/A/B' -> '/Game/A/B.B'"""
    last = p.rsplit("/", 1)[-1]
    return p if "." in last else "{}.{}".format(p, last)


def exists(p):
    return EAL.does_asset_exist(p)


def load(p):
    return EAL.load_asset(p)


def save(p):
    return EAL.save_asset(p, only_if_is_dirty=False)


def resolve_class(parent):
    """parent: unreal class, '/Script/Mod.Class', or '/Game/..BP' path -> UClass"""
    if not isinstance(parent, str):
        return parent
    if parent.startswith("/Script/"):
        c = unreal.load_class(None, parent)
        if c is None:
            raise RuntimeError("class not found: " + parent)
        return c
    if parent.startswith("/Game/") or parent.startswith("/"):
        p = parent
        if p.endswith("_C"):
            c = unreal.load_class(None, p)
            if c:
                return c
            p = p[:-2].rsplit(".", 1)[0]
        a = load(p)
        if a is None:
            raise RuntimeError("blueprint not found: " + parent)
        return a.generated_class()
    c = getattr(unreal, parent, None)
    if c is None:
        raise RuntimeError("class not found: " + parent)
    return c.static_class()


def create_bp(path, parent, kind="actor"):
    """Create (or return existing) Blueprint. kind: actor|widget|anim|macro"""
    if exists(path):
        return False
    pkg, name = path.rsplit("/", 1)
    at = unreal.AssetToolsHelpers.get_asset_tools()
    if kind == "widget":
        f = unreal.WidgetBlueprintFactory()
        f.set_editor_property("parent_class", resolve_class(parent or "/Script/UMG.UserWidget"))
        a = at.create_asset(name, pkg, unreal.WidgetBlueprint, f)
    else:
        f = unreal.BlueprintFactory()
        f.set_editor_property("parent_class", resolve_class(parent))
        a = at.create_asset(name, pkg, unreal.Blueprint, f)
    if a is None:
        raise RuntimeError("create failed: " + path)
    save(path)
    print("CREATED:", path)
    return True


def compile_bp(path, quiet=False):
    """Compile through the engine BlueprintTools toolset (gives errors), fall back to library."""
    res = None
    try:
        import vibeue
        res = vibeue.exec_tool(TOOLS, "compile_blueprint", {"blueprint": {"refPath": objpath(path)}})
    except Exception as e:  # noqa
        res = {"exception": str(e)}
    bp = load(path)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    save(path)
    if not quiet:
        print("COMPILE", path, "->", json.dumps(res)[:1500] if res is not None else "ok")
    return res


def var(bp, name, vtype, default="", array=False, container="", editable=False, expose=False,
        category=""):
    """Add a member variable if missing; optionally instance-editable / expose-on-spawn."""
    if not BS.variable_exists(bp, name):
        ok = BS.add_member_variable(bp, name, vtype, default, array, container)
        if not ok:
            print("  !! add var failed:", bp, name, vtype)
            return False
    elif default != "":
        BS.set_variable_default_value(bp, name, default)
    if editable or expose or category:
        b = load(bp)
        if editable:
            unreal.BlueprintEditorLibrary.set_blueprint_variable_instance_editable(b, name, True)
        if expose:
            unreal.BlueprintEditorLibrary.set_blueprint_variable_expose_on_spawn(b, name, True)
        if category:
            try:
                unreal.BlueprintEditorLibrary.set_blueprint_variable_category(b, name, category)
            except Exception:
                pass
    return True


def func(bp, name, inputs=(), outputs=(), pure=False):
    """Create a function graph with parameters. inputs/outputs: [(name, type), ...]"""
    if not BS.function_exists(bp, name):
        import vibeue
        vibeue.exec_tool(TOOLS, "add_function_graph", {"blueprint": {"refPath": objpath(bp)}, "graph_name": name})
    have_in = {p.parameter_name for p in BS.get_function_parameters(bp, name) if not p.is_output}
    have_out = {p.parameter_name for p in BS.get_function_parameters(bp, name) if p.is_output}
    for n, t in inputs:
        if n not in have_in:
            if not BS.add_function_parameter(bp, name, n, t, False):
                print("  !! input param failed", name, n, t)
    for n, t in outputs:
        if n not in have_out:
            if not BS.add_function_parameter(bp, name, n, t, True):
                print("  !! output param failed", name, n, t)
    if pure:
        try:
            b = load(bp)
            unreal.BlueprintEditorLibrary.set_blueprint_function_pure(b, name, True) if hasattr(
                unreal.BlueprintEditorLibrary, "set_blueprint_function_pure") else None
        except Exception:
            pass
    return True


def nodes_of(bp, graph, flt=""):
    return BS.get_nodes_in_graph(bp, graph, 0, flt, False)


def node_id(bp, graph, title_part):
    for n in BS.get_nodes_in_graph(bp, graph, 0, "", False):
        if title_part in n.node_title.replace("\n", " "):
            return n.node_id
    return ""


def pins(bp, graph, nid):
    return [(p.pin_name, p.pin_type, "in" if p.is_input else "out") for p in BS.get_node_pins(bp, graph, nid)]


def key(bp, search, must="", node_class=""):
    """spawner key via discover_nodes; 'must' substring filters the key."""
    for m in BS.discover_nodes(bp, search, "", 60):
        if must and must not in m.spawner_key:
            continue
        if node_class and m.node_class != node_class:
            continue
        return m.spawner_key
    return ""


def N(ref, ntype, **params):
    """Node descriptor for build_graph."""
    return {"ref": ref, "type": ntype, "params": {k: str(v) for k, v in params.items()}}


def FC(ref, cls, fn, **extra):
    d = {"class": cls, "function": fn}
    d.update(extra)
    return N(ref, "function_call", **d)


def C(a, b):
    return {"from_": a, "to": b}


def D(ref, pin, value):
    return {"node_ref": ref, "pin_name": pin, "value": str(value)}


def graph(bp, graph_name, nodes, conns=(), defaults=(), layout=True, compile_after=True, label=""):
    r = BS.build_graph(bp, graph_name, list(nodes), list(conns), list(defaults), layout, compile_after)
    tag = label or graph_name
    print("GRAPH {} [{}]: success={} nodes={}/{} conns={}/{} defaults={}/{}".format(
        bp.rsplit("/", 1)[-1], tag, r.success, r.nodes_created, r.nodes_created + r.nodes_failed,
        r.connections_made, r.connections_made + r.connections_failed,
        r.defaults_set, r.defaults_set + r.defaults_failed))
    for e in r.errors:
        print("   ERR:", e)
    for w in r.warnings:
        print("   WARN:", w)
    return r


def set_cdo(bp, prop, value):
    ok = BS.set_property(bp, prop, value)
    if not ok:
        print("  !! set_property failed", bp, prop, value)
    return ok


def comp(bp, ctype, name, parent=""):
    if not BS.component_exists(bp, name):
        ok = BS.add_component(bp, ctype, name, parent)
        if not ok:
            print("  !! add_component failed", bp, ctype, name)
        return ok
    return True


def cprop(bp, cname, prop, value):
    ok = BS.set_component_property(bp, cname, prop, str(value))
    if not ok:
        print("  !! set_component_property failed", bp, cname, prop, value)
    return ok


def ensure_dirs(*dirs):
    for d in dirs:
        EAL.make_directory(d)
