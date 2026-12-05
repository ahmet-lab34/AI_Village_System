"""Print a Behavior Tree with its decorators, services and key properties. args: [tree path]
(default BT_Bandit). Used to check decorator values such as StringValue/IntValue (debug.md 1-2)."""
import sys  # noqa: E402
# The agent's MCP runner defines HM_STEPS; the editor's "py <file> <args>" command passes sys.argv instead.
HM_STEPS = globals().get("HM_STEPS") or sys.argv[1:]
import json
import unreal
BTS = unreal.BehaviorTreeService
P = (HM_STEPS or ["/Game/Hollowmere/AI/Bandit/BT_Bandit"])[0]
t = json.loads(BTS.get_tree(P))
KEEP = ("BlackboardKey", "IntValue", "StringValue", "BasicOperation", "FlowAbortMode", "WaitTime", "AcceptableRadius",
        "NewState", "BarkName", "EQSRequest", "Interval", "ClearNeedCover", "RandomDeviation", "ActivityRequirements", "Radius", "bCallTickOnSearchStart", "TimeLimit")
def short(p):
    out = []
    for k, v in (p or {}).items():
        if k in KEEP:
            v = v.replace('(SelectedKeyName=', '').replace(',bNoneIsAllowedValue=False)', '').replace("/Script/AIModule.EnvQuery'/Game/Hollowmere/AI/Bandit/", "")
            out.append("%s=%s" % (k, v[:60]))
    return " ".join(out)
def walk(n, d=0):
    print("  " * d + "%s [%s] %s" % (n.get("name"), n.get("class"), short(n.get("properties"))))
    for x in n.get("decorators", []):
        print("  " * d + "   @D %s %s" % (x.get("class"), short(x.get("properties"))))
    for x in n.get("services", []):
        print("  " * d + "   @S %s %s" % (x.get("class"), short(x.get("properties"))))
    for c in n.get("children", []):
        walk(c, d + 1)
walk(t)
