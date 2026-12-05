"""PIE shop probe. Commands: state | tpshop <cm> | interact | ui <code> | gold <n> | hour <h> | sel"""
import sys  # noqa: E402
# The agent's MCP runner defines HM_STEPS; the editor's "py <file> <args>" command passes sys.argv instead.
HM_STEPS = globals().get("HM_STEPS") or sys.argv[1:]

import math
import unreal


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def first(w, path):
    a = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.load_class(None, path))
    return a[0] if a else None


def txt(widget, name):
    try:
        return str(widget.get_editor_property(name).get_text())
    except Exception as e:  # noqa
        return "?(%s)" % e


def state(w, p, shop, tod, mira):
    print("hour %.2f day %s | gold %s items %s | shopOpen %s prompt '%s'" % (
        tod.get_editor_property("Hours"), tod.get_editor_property("Day"), p.get_editor_property("Gold"),
        list(p.get_editor_property("ItemCounts")), p.get_editor_property("bShopOpen"), p.get_editor_property("PromptMsg")))
    if shop:
        d = (mira.get_actor_location() - shop.get_actor_location()).length() if mira else -1
        print("  shop stock %s | IsOpen %s VendorReady %s | Mira %.0f cm from shop | sign '%s' | ember unlocked %s" % (
            list(shop.get_editor_property("Stock")), shop.call_method("IsOpen"), shop.call_method("VendorReady"), d,
            shop.get_editor_property("Sign").get_editor_property("text"), shop.get_editor_property("bEmberUnlocked")))
    ui = p.get_editor_property("ShopUI")
    if ui:
        print("  UI in viewport %s sel %s | gold '%s' | info '%s' | msg '%s'" % (
            ui.is_in_viewport(), ui.get_editor_property("Sel"), txt(ui, "GoldT"), txt(ui, "InfoT"), txt(ui, "MsgT")))
        rows = ui.get_editor_property("RowWidgets")
        for i, r in enumerate(rows):
            print("   row%d  %-22s %-6s %-9s %s" % (i, txt(r, "NameT"), txt(r, "PriceT"), txt(r, "StockT"), txt(r, "OwnedT")))


def main():
    w = world()
    if not w:
        print("no PIE world")
        return
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    p = pc.get_controlled_pawn()
    shop = first(w, "/Game/Hollowmere/Core/BP_Shop.BP_Shop_C")
    tod = first(w, "/Game/Hollowmere/Core/BP_TimeOfDay.BP_TimeOfDay_C")
    mira = first(w, "/Game/Hollowmere/Characters/BP_Mira.BP_Mira_C")
    steps = list(HM_STEPS)  # noqa: F821
    i = 0
    while i < len(steps):
        s = steps[i]
        if s == "state":
            state(w, p, shop, tod, mira)
        elif s == "tpshop":
            dist = float(steps[i + 1]); i += 1
            yaw = shop.get_actor_rotation().yaw
            f = unreal.Vector(math.cos(math.radians(yaw)), math.sin(math.radians(yaw)), 0.0)
            loc = shop.get_actor_location() + f * dist + unreal.Vector(0, 0, 100)
            p.set_actor_location(loc, False, True)
            pc.set_control_rotation(unreal.Rotator(roll=0.0, pitch=-8.0, yaw=yaw + 180.0))
            print("player %.0f cm in front of the stall" % dist)
        elif s == "interact":
            p.call_method("InInteract")
            print("InInteract")
        elif s == "ui":
            c = int(steps[i + 1]); i += 1
            p.call_method("InUI", (c,))
            print("InUI", c)
        elif s == "gold":
            n = int(steps[i + 1]); i += 1
            p.call_method("AddGold", (n - p.get_editor_property("Gold"),))  # Gold is not instance-editable
            print("gold set", p.get_editor_property("Gold"))
        elif s == "hour":
            h = float(steps[i + 1]); i += 1
            cur = tod.get_editor_property("Hours")
            tod.call_method("SkipHours", ((h - cur) % 24.0,))
            print("hour", round(cur, 2), "->", round(tod.get_editor_property("Hours"), 2))
        elif s == "unlock":
            shop.call_method("UnlockLocked")
            print("ember unlocked")
        i += 1


main()
