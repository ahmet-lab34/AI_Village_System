"""Thin wrapper over the engine EditorToolset BlueprintTools graph DSL (write_graph_dsl / read_graph_dsl).
Runs inside the editor. Every helper returns plain Python data.

Macros understood by write() (expanded before the code is sent):
  T.Field            -> (Class|PDAAITuning|GetField :self (Variables|Default|GetTuning))
  @Var               -> (Variables|Default|GetVar)
  @Cat:Var           -> (Variables|Cat|GetVar)
  (set! Var x)       -> (Variables|Default|SetVar x)
  (set! Cat:Var x)   -> (Variables|Cat|SetVar x)
  :KeyName "Key"     -> :KeyName (Utilities|Name|MakeLiteralName :Value "Key")
                        (Blackboard KeyName pins are by-ref, so a literal cannot be typed into them)
"""
import json
import re

import unreal

T = "editor_toolset.toolsets.blueprint.BlueprintTools"
IDENT = "[A-Za-z_][A-Za-z0-9_]*"


def _x(tool, args):
    import vibeue
    r = vibeue.exec_tool(T, tool, args)
    if isinstance(r, str):
        try:
            r = json.loads(r)
        except Exception:
            pass
    return r


def objpath(p):
    last = p.rsplit("/", 1)[-1]
    return p if "." in last else "{}.{}".format(p, last)


def bpref(bp):
    return {"refPath": objpath(bp)}


def graphs(bp):
    r = _x("list_graphs", {"blueprint": bpref(bp)})
    v = r.get("returnValue", r) if isinstance(r, dict) else r
    return [g["refPath"] if isinstance(g, dict) else g for g in (v or [])]


def gref(bp, name):
    for g in graphs(bp):
        if g.rsplit(":", 1)[-1] == name or g.rsplit(".", 1)[-1] == name:
            return {"refPath": g}
    return {"refPath": "{}:{}".format(objpath(bp), name)}


def add_function(bp, name):
    return _x("add_function_graph", {"blueprint": bpref(bp), "graph_name": name})


def remove_function(bp, name):
    return _x("remove_function_graph", {"blueprint": bpref(bp), "graph_name": name})


def find(bp, graph_name, flt):
    r = _x("find_node_types", {"graph": gref(bp, graph_name), "type_id_filter": flt})
    return r.get("returnValue", r) if isinstance(r, dict) else r


def type_pins(bp, graph_name, type_id):
    r = _x("get_node_type_pins", {"graph": gref(bp, graph_name), "type_id": type_id})
    return r.get("returnValue", r) if isinstance(r, dict) else r


def pins_short(bp, graph_name, type_id):
    r = type_pins(bp, graph_name, type_id)
    if not isinstance(r, dict):
        return str(r)[:300]
    ins = ["{}:{}{}".format(p["name"], p["type_id"], "=" + p["value"] if p.get("value") else "")
           for p in r.get("input_pins", [])]
    outs = ["{}:{}".format(p["name"], p["type_id"]) for p in r.get("output_pins", [])]
    return "IN[" + ", ".join(ins) + "] OUT[" + ", ".join(outs) + "]"


def expand(code):
    code = re.sub(':KeyName "(' + IDENT + ')"', r':KeyName (Utilities|Name|MakeLiteralName :Value "\1")', code)
    code = re.sub(r"\bT\.(" + IDENT + ")",
                  lambda m: "(Class|PDAAITuning|Get{} :self (Variables|Default|GetTuning))".format(m.group(1)), code)
    code = re.sub("@(" + IDENT + "):(" + IDENT + ")",
                  lambda m: "(Variables|{}|Get{})".format(m.group(1), m.group(2)), code)
    code = re.sub("@(" + IDENT + ")", lambda m: "(Variables|Default|Get{})".format(m.group(1)), code)
    code = re.sub(r"\(set! (" + IDENT + "):(" + IDENT + ") ",
                  lambda m: "(Variables|{}|Set{} ".format(m.group(1), m.group(2)), code)
    code = re.sub(r"\(set! (" + IDENT + ") ", lambda m: "(Variables|Default|Set{} ".format(m.group(1)), code)
    return code


def ok(r):
    s = json.dumps(r) if not isinstance(r, str) else r
    return not any(k in s.lower() for k in ("error", "exception", "failed"))


def write(bp, graph_name, code):
    """Returns None on success, else the error text (never raises)."""
    try:
        r = _x("write_graph_dsl", {"graph": gref(bp, graph_name), "code": expand(code)})
    except Exception as e:  # noqa
        return str(e)
    return None if (r is None or ok(r)) else json.dumps(r)[:1500]


def read(bp, graph_name):
    r = _x("read_graph_dsl", {"graph": gref(bp, graph_name)})
    return r.get("returnValue", r) if isinstance(r, dict) else r
