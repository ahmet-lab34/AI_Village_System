"""Shared builders for blackboards and Behavior Trees (runs INSIDE the editor).

Used by 10_villagers.py and the later AI layers; 09_bandits.py keeps its own first copy of the same helpers.
A tree is described with N(...) nodes (class, name, props, blackboard keys, decorators, services, children)
and built one top-level branch per job, so every editor call stays inside the 30 s Python limit.
"""
import json

import unreal

BTS = unreal.BehaviorTreeService
BBS = unreal.BlackboardService


def exists(p):
    return unreal.EditorAssetLibrary.does_asset_exist(p)


# ----------------------------------------------------------------------------- blackboard
def _kname(k):
    for a in ("key_name", "name", "entry_name"):
        v = getattr(k, a, None)
        if v:
            return str(v)
    return str(k)


def make_bb(path, keys, classes=None):
    """keys: [(name, type, doc)]; classes: {key: class or enum path} for Object / Enum keys."""
    if not exists(path):
        BBS.create_blackboard(path)
    have = {_kname(k) for k in BBS.get_blackboard_keys(path)}
    for n, t, doc in keys:
        if n not in have:
            err = BBS.add_blackboard_key(path, n, t)
            if err:
                print("  !! bb key", n, err)
        BBS.set_blackboard_key_metadata(path, n, "Hollowmere", doc)
    for n, cls in (classes or {}).items():
        err = BBS.set_blackboard_key_object_class(path, n, cls)
        if err:
            print("  !! bb class", n, err)
    print("BB", path.rsplit("/", 1)[-1], "keys:", sorted(_kname(k) for k in BBS.get_blackboard_keys(path)))


# ----------------------------------------------------------------------------- tree description
class N:
    def __init__(self, cls, name="", props=None, keys=None, decos=(), svcs=(), kids=()):
        self.cls, self.name, self.props, self.keys = cls, name, props or {}, keys or {}
        self.decos, self.svcs, self.kids = decos, svcs, kids


def fv(v, key=""):
    """FValueOrBBKey_* text: a default value, optionally bound to a blackboard key."""
    return '(DefaultValue=%s,Key="%s")' % (v, key)


def bbd(key, op=None, abort="Both"):
    """Blackboard decorator. op: Set/NotSet for bool/object keys, an int for enum keys (== value)."""
    props = {"FlowAbortMode": abort, "NotifyObserver": "ResultChange"}
    if isinstance(op, int):
        # editor-made enums name their entries NewEnumeratorN; PreSave rebuilds IntValue from StringValue
        props.update({"ArithmeticOperation": "Equal", "StringValue": "NewEnumerator%d" % op, "IntValue": str(op)})
    elif op == "NotSet":
        # BasicOperation=NotSet written through the tool left the runtime test at "Is Set" (see debug.md):
        # an inverted "Is Set" is the same test and the runtime reads bInverseCondition directly
        props.update({"BasicOperation": "Set", "bInverseCondition": "True"})
    else:
        props["BasicOperation"] = op or "Set"
    return ("BTDecorator_Blackboard", props, {"BlackboardKey": key})


def time_limit(seconds, key=""):
    return ("BTDecorator_TimeLimit", {"TimeLimit": fv(seconds, key)}, {})


def wait(t, dev=0.0, key=""):
    return N("BTTask_Wait", props={"WaitTime": fv(t, key), "RandomDeviation": fv(dev)})


def move(key, radius=80.0, rkey="", strafe=False):
    props = {"AcceptableRadius": fv(radius, rkey)}
    if strafe:
        props["bAllowStrafe"] = fv("True")
    return N("BTTask_MoveTo", props=props, keys={"BlackboardKey": key})


def face(key, precision=12.0):
    return N("BTTask_RotateToFaceBBEntry", props={"Precision": fv(precision)}, keys={"BlackboardKey": key})


def service(cls, interval, dev=0.0, tick_on_start=False):
    props = {"Interval": str(interval), "RandomDeviation": str(dev)}
    if tick_on_start:
        props["bCallTickOnSearchStart"] = "True"
    return (cls, props, {})


# ----------------------------------------------------------------------------- tree builder
class TreeBuilder:
    """Builds tree_fn() into the asset at bt (blackboard bb). jobs() = empty in place, top node + services,
    one job per top-level child, compile. The asset is emptied IN PLACE, never deleted: deleting it nulls
    the RunBehaviorTree pins that point at it (debug.md)."""

    def __init__(self, bt, bb, tree_fn):
        self.bt, self.bb, self.tree_fn = bt, bb, tree_fn
        self.errors = []

    def _chk(self, what, r):
        s = r if isinstance(r, str) else ""
        ok = getattr(r, "success", None)
        if (s and s.startswith("ERROR")) or ok is False:
            self.errors.append("%s -> %s" % (what, getattr(r, "error", getattr(r, "error_message", r))))
        return r

    def _sub(self, path, props, keys):
        for k, v in keys.items():
            self._chk("%s.%s" % (path, k), BTS.set_node_blackboard_key(self.bt, path, k, v))
        for k, v in props.items():
            self._chk("%s.%s" % (path, k), BTS.set_node_property_value(self.bt, path, k, v))

    def build_node(self, parent, n):
        path = self._chk("add " + n.cls, BTS.add_node(self.bt, parent, n.cls))
        if not path or path.startswith("ERROR"):
            return
        self._sub(path, n.props, n.keys)
        for cls, props, keys in n.decos:
            d = self._chk("deco " + cls, BTS.add_decorator(self.bt, path, cls))
            if d and not d.startswith("ERROR"):
                self._sub(d, props, keys)
        for cls, props, keys in n.svcs:
            s = self._chk("svc " + cls, BTS.add_service(self.bt, path, cls))
            if s and not s.startswith("ERROR"):
                self._sub(s, props, keys)
        for k in n.kids:
            self.build_node(path, k)
        if n.name:
            err = BTS.set_node_name(self.bt, path, n.name)
            if err:
                self.errors.append("name %s -> %s" % (n.name, err))

    def create(self):
        if not exists(self.bt):
            err = BTS.create_behavior_tree(self.bt, self.bb)
            print("BT created:", err or "ok")
            return
        del self.errors[:]
        t = json.loads(BTS.get_tree(self.bt))
        if t.get("children"):
            top = t["children"][0]
            for c in reversed(top.get("children", [])):
                err = BTS.remove_node(self.bt, c["path"])
                if err:
                    self.errors.append("remove %s -> %s" % (c["path"], err))
            for sub in reversed(top.get("services", []) + top.get("decorators", [])):
                err = BTS.remove_sub_node(self.bt, sub["path"])
                if err:
                    self.errors.append("remove %s -> %s" % (sub["path"], err))
        print("BT emptied in place:", "ok" if not self.errors else self.errors)

    def branch(self, i):
        def job():
            del self.errors[:]
            t = self.tree_fn()
            if i < 0:
                kids = json.loads(BTS.get_tree(self.bt)).get("children", [])
                path = kids[0]["path"] if kids else self._chk("add top", BTS.add_node(self.bt, "Root", t.cls))
                for cls, props, keys in t.svcs:
                    s = self._chk("svc " + cls, BTS.add_service(self.bt, path, cls))
                    if s and not s.startswith("ERROR"):
                        self._sub(s, props, keys)
            else:
                top = json.loads(BTS.get_tree(self.bt))["children"][0]["path"]
                self.build_node(top, t.kids[i])
            print("BT", self.bt.rsplit("/", 1)[-1], "branch", i, "->", "ok" if not self.errors else self.errors)
        return job

    def finish(self):
        t = self.tree_fn()
        top = json.loads(BTS.get_tree(self.bt))["children"][0]["path"]
        err = BTS.set_node_name(self.bt, top, t.name or "Brain")
        print("rename top:", err or "ok")
        print("compile:", BTS.compile_and_save(self.bt) or "ok")
        print("validate:", list(BTS.validate_tree(self.bt)) or "clean")

    def jobs(self):
        return [self.create, self.branch(-1)] + [self.branch(i) for i in range(len(self.tree_fn().kids))] + [self.finish]
