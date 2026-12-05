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


def _loose_types(t):
    """Spellings a type may have: with and without the C++ F/U/A prefix and the _C class suffix."""
    t = str(t).lower().replace(" ", "")
    for pre in ("struct:", "object:", "class:", "enum:"):
        t = t.replace(pre, "")
    if t.endswith("_c"):
        t = t[:-2]
    t = {"double": "float", "real": "float", "int32": "int", "integer": "int", "boolean": "bool"}.get(t, t)
    return {t, t[1:]} if len(t) > 1 and t[0] in "fua" else {t}


def func(bp, name, inputs=(), outputs=(), pure=False, strict=False):
    """Create a function graph with parameters. inputs/outputs: [(name, type), ...]

    The default only ADDS missing parameters. strict=True makes the list the whole signature: parameters that
    are not in it are removed. Signature steps use strict, because a renamed parameter otherwise stays on the
    function next to the new one, and call nodes saved without its pin fail to compile after the next editor
    restart ("Could not find a pin for the parameter ...", see debug.md). A type change is only reported."""
    if not BS.function_exists(bp, name):
        import vibeue
        vibeue.exec_tool(TOOLS, "add_function_graph", {"blueprint": {"refPath": objpath(bp)}, "graph_name": name})
    have = list(BS.get_function_parameters(bp, name))
    if strict:
        want = {(n, False): t for n, t in inputs}
        want.update({(n, True): t for n, t in outputs})
        for p in have:
            k = (p.parameter_name, bool(p.is_output))
            if k not in want:
                # The engine tool edits the entry node's saved UserDefinedPins. BlueprintService's
                # remove_function_parameter only dropped the visible pin: the parameter looked gone, compiled,
                # saved, and came back on the next editor start (debug.md bug 17).
                import vibeue
                short = bp.rsplit("/", 1)[-1].split(".")[0]
                vibeue.exec_tool(TOOLS, "remove_function_param", {
                    "graph": {"refPath": "%s.%s:%s" % (bp.split(".")[0], short, name)},
                    "param_name": p.parameter_name, "input_param": not p.is_output})
                print("  - removed stale param %s.%s (%s)" % (name, p.parameter_name, "out" if p.is_output else "in"))
            else:
                got = getattr(p, "parameter_type", "")
                if got and not (_loose_types(got) & _loose_types(want[k])):
                    print("  ?? param type differs %s.%s: has %s, spec %s" % (name, p.parameter_name, got, want[k]))
        have = list(BS.get_function_parameters(bp, name))
        # Read the signature back: the first strict run printed "removed" for SetAIState.TagName and
        # PickLine.Event, but both were still on the functions afterwards (debug.md bug 17).
        left = [p.parameter_name for p in have if (p.parameter_name, bool(p.is_output)) not in want]
        if left:
            print("  !! stale params still on %s.%s: %s" % (bp.rsplit("/", 1)[-1], name, left))
    have_in = {p.parameter_name for p in have if not p.is_output}
    have_out = {p.parameter_name for p in have if p.is_output}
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


# ----------------------------------------------------------------------------- graph helpers
def fn_ids(bp, fname):
    """(entry_id, result_id) of a function graph."""
    e = r = ""
    for n in BS.get_nodes_in_graph(bp, fname, 0, "", False):
        if n.node_type == "K2Node_FunctionEntry":
            e = n.node_id
        elif n.node_type == "K2Node_FunctionResult":
            r = n.node_id
    return e, r


def wipe(bp, graph_name, keep=("K2Node_FunctionEntry", "K2Node_FunctionResult")):
    """Delete every node of a graph except entry/result (idempotent rebuilds)."""
    k = 0
    for n in BS.get_nodes_in_graph(bp, graph_name, 0, "", False):
        if n.node_type not in keep:
            BS.delete_node(bp, graph_name, n.node_id)
            k += 1
    return k


_KEYS = {}


def self_key(bp, fname):
    """spawner key for calling a Blueprint's own (or parent BP) function."""
    ck = (bp, fname)
    if ck in _KEYS:
        return _KEYS[ck]
    for m in BS.discover_nodes(bp, fname, "", 80):
        k = m.spawner_key
        if k.startswith("FUNC ") and k.endswith("::" + fname):
            _KEYS[ck] = k
            return k
    raise RuntimeError("no spawner key for {} in {}".format(fname, bp))


class G:
    """Accumulates a build_graph spec. Refs are auto-numbered when not given."""

    def __init__(self, bp, graph_name):
        self.bp, self.graph_name = bp, graph_name
        self.nodes, self.conns, self.defs = [], [], []
        self._i = 0

    def _r(self, ref):
        if ref:
            return ref
        self._i += 1
        return "n{}".format(self._i)

    def node(self, ntype, ref="", **p):
        ref = self._r(ref)
        self.nodes.append(N(ref, ntype, **p))
        return ref

    def call(self, cls, fn, ref="", **defaults):
        ref = self.node("function_call", ref, **{"class": cls, "function": fn})
        for k, v in defaults.items():
            self.d(ref, k, v)
        return ref

    def selfcall(self, fn, ref="", bp=None, **defaults):
        ref = self.node("spawner_key", ref, key=self_key(bp or self.bp, fn))
        for k, v in defaults.items():
            self.d(ref, k, v)
        return ref

    def key(self, spawner_key, ref="", **defaults):
        ref = self.node("spawner_key", ref, key=spawner_key)
        for k, v in defaults.items():
            self.d(ref, k, v)
        return ref

    def get(self, var, ref=""):
        return self.node("variable_get", ref, variable=var)

    def set(self, var, ref=""):
        return self.node("variable_set", ref, variable=var)

    def tun(self, field, ref=""):
        t = self.get("Tuning")
        m = self.node("member_get", ref, member=field, **{"class": "PDA_AITuning_C"})
        self.c(t + ".Tuning", m + ".self")
        return m

    def math(self, fn, a=None, b=None, ref="", cls="KismetMathLibrary"):
        """binary math: a/b are 'ref.pin' strings or literal values."""
        r = self.call(cls, fn, ref)
        for pin, v in (("A", a), ("B", b)):
            if v is None:
                continue
            if isinstance(v, str) and "." in v and not v.replace(".", "").replace("-", "").isdigit():
                self.c(v, r + "." + pin)
            else:
                self.d(r, pin, v)
        return r

    def c(self, a, b):
        self.conns.append(C(a, b))

    def d(self, ref, pin, value):
        self.defs.append(D(ref, pin, value))

    def chain(self, *refs):
        """exec chain: 'X' means X.then / X.execute; explicit 'X.pin' kept."""
        for a, b in zip(refs, refs[1:]):
            self.c(a if "." in a else a + ".then", b if "." in b else b + ".execute")

    def build(self, layout=True, compile_after=True, label=""):
        return graph(self.bp, self.graph_name, self.nodes, self.conns, self.defs, layout, compile_after, label)


def collision(bp, cname, profile):
    """Set a component's collision profile (BodyInstance import text keeps the other fields)."""
    return cprop(bp, cname, "BodyInstance", '(CollisionProfileName="{}")'.format(profile))


def dispatcher(bp, name, params=()):
    """(Re)create an event dispatcher with exactly these params [(name, type)]."""
    BS.remove_event_dispatcher(bp, name)
    BS.add_event_dispatcher(bp, name)
    for pn, pt in params:
        BS.add_event_dispatcher_parameter(bp, name, pn, pt)


# ----------------------------------------------------------------------------- time-boxed job runner
def run_steps(steps, requested, budget=16.0):
    """Run named steps inside the 30 s execute_python_code limit.
    steps[name] is a callable or a list of callables (jobs). A request "name@k" resumes at job k.
    When the budget runs out the runner prints "CONTINUE name@k" and the driver calls again."""
    import time
    t0 = time.time()
    for req in requested:
        name, _, start = req.partition("@")
        jobs = steps[name]
        if callable(jobs):
            jobs = [jobs]
        k = int(start or 0)
        while k < len(jobs):
            if time.time() - t0 > budget:
                rest = ["{}@{}".format(name, k)] + [r for r in requested[requested.index(req) + 1:]]
                print("CONTINUE " + " ".join(rest))
                return
            jobs[k]()
            k += 1
    print("ALL DONE")


def cdo_comp(bp, comp_prop, **props):
    """Edit an inherited (native) component on the Blueprint's class default object, e.g.
    cdo_comp(bp, "mesh", skeletal_mesh_asset=asset). set_component_property cannot reach these."""
    b = load(bp)
    cdo = unreal.get_default_object(b.generated_class())
    c = cdo.get_editor_property(comp_prop)
    for k, v in props.items():
        try:
            c.set_editor_property(k, v)
        except Exception as e:  # noqa
            print("  !! cdo_comp", bp, comp_prop, k, e)
    unreal.EditorAssetLibrary.save_loaded_asset(b, False)
    return c
