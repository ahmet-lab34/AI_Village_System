"""Layer 7 - Mira's Goods (the shop).
BP_Shop (sign OPEN/CLOSED, stock from DT_Items, restock once a day at ShopRestockHour, buy/sell, Ember unlock),
WBP_Shop + WBP_ShopRow (keyboard UI), BP_Player shop hooks (E interact, InUI codes, prompt, item counts),
BP_Mira GreetEvent override (welcome when the shop is open, "closed" line when it is closed), BP_Shop placed at the stall.

Steps (resumable driver): assets sigs layout shop ui player mira place
Every step is a list of small jobs so one editor call stays inside the 30 s Python limit. Idempotent.
Run with PIE stopped (assets made during PIE are not found by the Blueprint tools until it ends).

Rules kept from earlier layers (see debug.md):
  - impure calls (VendorReady, ItemInfo, ItemCount, Buy, Sell, HasShop) are bound with (bind ...) before use;
    an impure call nested in a return, select or operator never runs
  - signatures use strict=True so a renamed parameter cannot leave a stale pin behind
  - no function parameter shares a name with a member variable or a widget (widget names end in T)
"""
import importlib
import math
import sys

AGENT_DIR = r"C:\Users\ahmet\OneDrive\Documents\Unreal Projects\Hollowmere\Tools\AgentScripts"
if AGENT_DIR not in sys.path:
    sys.path.insert(0, AGENT_DIR)
import unreal  # noqa: E402
import hmlib  # noqa: E402
import dsl  # noqa: E402
import hm_world  # noqa: E402
for _m in (hmlib, dsl, hm_world):
    importlib.reload(_m)

BS = unreal.BlueprintService
CH = "/Game/Hollowmere/Characters"
CORE = "/Game/Hollowmere/Core"
DATA = "/Game/Hollowmere/Data"
UI = "/Game/Hollowmere/UI"
DA = DATA + "/DA_AITuning.DA_AITuning"
DT_ITEMS = DATA + "/DT_Items.DT_Items"

SHOP = CORE + "/BP_Shop"
SHOP_UI = UI + "/WBP_Shop"
ROW_UI = UI + "/WBP_ShopRow"
PLAYER = CH + "/BP_Player"
MIRA = CH + "/BP_Mira"
TOD_C = CORE + "/BP_TimeOfDay.BP_TimeOfDay_C"
MIRA_C = MIRA + ".BP_Mira_C"
SHOP_C = SHOP + ".BP_Shop_C"
SHOP_UI_C = SHOP_UI + ".WBP_Shop_C"
ROW_UI_C = ROW_UI + ".WBP_ShopRow_C"
EMBER_INDEX = 8  # DT_Items row order (hm_data.ITEMS): the locked Warden's Ember is the last row
FONT = '(FontObject="/Engine/EngineFonts/Roboto.Roboto",TypefaceFontName="{face}",Size={size})'
STALL = (-262.0, 172.0)   # stall centre in metres, same as 05_world_place.py
SQUARE = (-280.0, 180.0)  # VILLAGE_SQ in 05_world_place.py: the counter (local +X) faces it
SHOP_LABEL = "Shop_MirasGoods"
VENDOR_RANGE = 400.0      # cm: Mira counts as "at the stall" inside this radius of the shop actor

TOKENS = {"$DT_ITEMS": DT_ITEMS, "$TOD_C": TOD_C, "$MIRA_C": MIRA_C, "$SHOP_UI_C": SHOP_UI_C,
          "$SHOP_C": SHOP_C, "$ROW_UI_C": ROW_UI_C, "$EMBER": str(EMBER_INDEX), "$VRANGE": "%.1f" % VENDOR_RANGE}


def X(code):
    """Fill $TOKENS (longest first) into DSL code."""
    for k in sorted(TOKENS, key=len, reverse=True):
        code = code.replace(k, TOKENS[k])
    return code


# ----------------------------------------------------------------------------- small helpers (as in 10)
def write(bp, graph_name, code):
    err = dsl.write(bp, graph_name, code)
    print("DSL", bp.rsplit("/", 1)[-1], graph_name, "->", "ok" if err is None else err)
    return err is None


def F(bp, name, code):
    """Job: (re)write one function body (signature created by the sigs step)."""
    def job():
        hmlib.wipe(bp, name)
        write(bp, name, X(code))
    return job


def O(bp, name, code):
    """Job: override a parent Blueprint function, then write its body."""
    def job():
        if not BS.function_exists(bp, name) or not [g for g in dsl.graphs(bp) if g.endswith(":" + name)]:
            BS.override_function(bp, name)
        hmlib.wipe(bp, name)
        write(bp, name, X(code))
    return job


def EG(bp, code):
    def job():
        hmlib.wipe(bp, "EventGraph", keep=())
        write(bp, "EventGraph", X(code))
    return job


def CMP(bp, quiet=False):
    return lambda: hmlib.compile_bp(bp, quiet=quiet)


# ----------------------------------------------------------------------------- assets
def make_assets():
    hmlib.ensure_dirs(CORE, UI)
    hmlib.create_bp(SHOP, "/Script/Engine.Actor")
    hmlib.create_bp(ROW_UI, "/Script/UMG.UserWidget", kind="widget")
    hmlib.create_bp(SHOP_UI, "/Script/UMG.UserWidget", kind="widget")
    # The first component added to an empty Actor Blueprint becomes its root, and a root ignores its relative
    # location, so the sign sat at the actor origin. A plain scene root keeps the sign's offset.
    hmlib.comp(SHOP, "SceneComponent", "Root")
    hmlib.comp(SHOP, "TextRenderComponent", "Sign")
    BS.set_root_component(SHOP, "Root")
    BS.reparent_component(SHOP, "Sign", "Root")
    # "Mira's working hours" board beside the stall: post, board and a text with the hours and the clock
    for c, cls in (("HoursPost", "StaticMeshComponent"), ("HoursBoard", "StaticMeshComponent"),
                   ("HoursText", "TextRenderComponent")):
        hmlib.comp(SHOP, cls, c)
        BS.reparent_component(SHOP, c, "Root")
    print([(c.component_name, c.attach_parent) for c in BS.get_component_hierarchy(SHOP)])
    hmlib.compile_bp(SHOP, quiet=True)


# ----------------------------------------------------------------------------- signatures
ROW_FUNCS = (("SetRow", (("Label", "text"), ("Price", "int"), ("Left", "int"), ("Owned", "int"),
                         ("Selected", "bool"), ("Locked", "bool")), (), False),)

SHOP_FUNCS = (("Init", (), (), False), ("Restock", (), (), False), ("HourCheck", (), (), False),
              ("IsOpen", (), (("Open", "bool"),), True),
              ("VendorReady", (), (("Ready", "bool"),), False),
              ("ItemInfo", (("Index", "int"),), (("ItemName", "text"), ("Price", "int"), ("Left", "int"),
                                                  ("Locked", "bool"), ("Desc", "text")), False),
              ("Buy", (("P", "BP_Player_C"), ("Index", "int")), (("Ok", "bool"), ("Msg", "text")), False),
              ("Sell", (("P", "BP_Player_C"), ("Index", "int")), (("Ok", "bool"), ("Msg", "text")), False),
              ("VendorSay", (("EventName", "name"),), (), False),
              ("UnlockLocked", (), (), False), ("UpdateSign", (), (), False), ("UpdatePanel", (), (), False),
              ("PlaceVendor", (), (), False))

SHOPUI_FUNCS = (("Init", (("P", "BP_Player_C"), ("S", "BP_Shop_C")), (), False), ("Refresh", (), (), False),
                ("MoveSel", (("Delta", "int"),), (), False), ("DoBuy", (), (), False), ("DoSell", (), (), False),
                ("SetMsg", (("Msg", "text"), ("Good", "bool")), (), False))

PLAYER_SHOP_FUNCS = (("HasShop", (), (("Ok", "bool"),), False), ("NearShop", (), (("Near", "bool"),), False),
                     ("OpenShop", (), (), False), ("CloseShop", (), (), False), ("UpdatePrompt", (), (), False),
                     ("AddItem", (("Index", "int"), ("Delta", "int")), (), False),
                     ("ItemCount", (("Index", "int"),), (("Count", "int"),), False))


def funcs(bp, table):
    for name, ins, outs, pure in table:
        hmlib.func(bp, name, ins, outs, pure=pure, strict=True)


def sig_row():
    funcs(ROW_UI, ROW_FUNCS)
    hmlib.compile_bp(ROW_UI, quiet=True)


def sig_shop():
    bp = SHOP
    hmlib.var(bp, "Tuning", "PDA_AITuning_C", DA)
    hmlib.var(bp, "Vendor", "BP_Villager_C")
    hmlib.var(bp, "TOD", "BP_TimeOfDay_C")
    hmlib.var(bp, "Stock", "int", "", array=True)
    hmlib.var(bp, "RowNames", "name", "", array=True)
    hmlib.var(bp, "bEmberUnlocked", "bool", "false")
    hmlib.var(bp, "RestockDay", "int", "-1")
    hmlib.var(bp, "SignState", "int", "-1")
    funcs(bp, SHOP_FUNCS)
    hmlib.compile_bp(bp, quiet=True)


def sig_shop_ui():
    bp = SHOP_UI
    hmlib.var(bp, "Tuning", "PDA_AITuning_C", DA)
    hmlib.var(bp, "Player", "BP_Player_C")
    hmlib.var(bp, "Shop", "BP_Shop_C")
    hmlib.var(bp, "RowWidgets", "WBP_ShopRow_C", "", array=True)
    hmlib.var(bp, "Sel", "int", "0")
    funcs(bp, SHOPUI_FUNCS)
    hmlib.compile_bp(bp, quiet=True)


def sig_player():
    bp = PLAYER
    hmlib.var(bp, "Shop", "BP_Shop_C")
    hmlib.var(bp, "ShopUI", "WBP_Shop_C")
    hmlib.var(bp, "bShopUIMade", "bool", "false")
    funcs(bp, PLAYER_SHOP_FUNCS)
    hmlib.compile_bp(bp, quiet=True)


def sig_mira():
    hmlib.var(MIRA, "Shop", "BP_Shop_C")
    hmlib.var(MIRA, "bHasShop", "bool", "false")
    hmlib.func(MIRA, "LinkShop", [("S", "BP_Shop_C")], strict=True)
    hmlib.compile_bp(MIRA, quiet=True)


# ----------------------------------------------------------------------------- widget layouts
class Layout:
    """WidgetService helpers (same pattern as hud_layout in 08_characters.py)."""

    def __init__(self, w):
        self.w = w
        self.WS = unreal.WidgetService

    def add(self, kind, name, parent):
        if not self.WS.widget_exists(self.w, name):
            r = self.WS.add_component(self.w, kind, name, parent)
            if not r.success:
                print("  !! add", name, r.error_message)

    def prop(self, name, p, v):
        if not self.WS.set_property(self.w, name, p, v):
            print("  !! set", name, p, v)

    def text(self, name, parent, size, face="Regular", color="(R=1,G=1,B=1,A=1)", value=""):
        self.add("TextBlock", name, parent)
        self.prop(name, "Font", FONT.format(face=face, size=size))
        self.prop(name, "ColorAndOpacity", "(SpecifiedColor=%s)" % color)
        self.prop(name, "ShadowOffset", "(X=1.0,Y=1.0)")
        self.prop(name, "ShadowColorAndOpacity", "(R=0,G=0,B=0,A=0.8)")
        if value:
            self.prop(name, "Text", value)


def row_layout():
    L = Layout(ROW_UI)
    L.add("Border", "Bg", "")
    L.prop("Bg", "Padding", "(Left=10,Top=3,Right=10,Bottom=3)")
    L.prop("Bg", "BrushColor", "(R=0.06,G=0.06,B=0.07,A=0.6)")
    L.add("HorizontalBox", "HB", "Bg")
    for name, fill, value in (("NameT", 3.0, "Item"), ("PriceT", 1.0, "0 g"), ("StockT", 1.3, "stock 0"),
                              ("OwnedT", 1.3, "you have 0")):
        L.text(name, "HB", 16, "Bold" if name == "NameT" else "Regular", value=value)
        L.prop(name, "Slot.Size", "(SizeRule=Fill,Value=%s)" % fill)
        L.prop(name, "Slot.VerticalAlignment", "VAlign_Center")
    print("validate:", L.WS.validate(ROW_UI))


def shop_layout():
    L = Layout(SHOP_UI)
    L.add("CanvasPanel", "Root", "")
    L.add("Border", "Panel", "Root")
    L.prop("Panel", "Slot.LayoutData", "(Offsets=(Left=0,Top=0,Right=800,Bottom=440),Anchors=(Minimum=(X=0.5,Y=0.5),"
           "Maximum=(X=0.5,Y=0.5)),Alignment=(X=0.5,Y=0.5))")
    L.prop("Panel", "Slot.bAutoSize", "False")
    L.prop("Panel", "Padding", "(Left=24,Top=16,Right=24,Bottom=16)")
    L.prop("Panel", "BrushColor", "(R=0.02,G=0.02,B=0.03,A=0.9)")
    L.add("VerticalBox", "Box", "Panel")
    L.text("TitleT", "Box", 28, "Bold", "(R=1,G=0.8,B=0.3,A=1)", "Mira's Goods")
    L.text("SubT", "Box", 13, "Regular", "(R=0.8,G=0.8,B=0.8,A=1)", "Open 08:00 - 20:00")
    L.text("GoldT", "Box", 18, "Bold", "(R=1,G=0.78,B=0.25,A=1)", "Your gold:  0")
    L.prop("GoldT", "Slot.Padding", "(Left=0,Top=6,Right=0,Bottom=6)")
    L.add("VerticalBox", "Rows", "Box")
    L.prop("Rows", "Slot.Padding", "(Left=0,Top=4,Right=0,Bottom=8)")
    L.text("InfoT", "Box", 15, "Italic", "(R=0.85,G=0.85,B=0.85,A=1)", "")
    L.prop("InfoT", "AutoWrapText", "True")
    L.text("MsgT", "Box", 17, "Bold", "(R=0.6,G=1,B=0.6,A=1)", "")
    L.prop("MsgT", "Slot.Padding", "(Left=0,Top=6,Right=0,Bottom=6)")
    L.text("FooterT", "Box", 13, "Regular", "(R=0.75,G=0.75,B=0.75,A=1)",
           "Up/Down  select      Enter  buy      Backspace  sell      E  close")
    print("validate:", L.WS.validate(SHOP_UI))


# ----------------------------------------------------------------------------- BP_Shop
def shop_defaults():
    bp = SHOP
    hmlib.cprop(bp, "Sign", "RelativeLocation", "(X=185,Y=0,Z=330)")
    hmlib.cprop(bp, "Sign", "HorizontalAlignment", "EHTA_Center")
    hmlib.cprop(bp, "Sign", "VerticalAlignment", "EVRTA_TextCenter")
    hmlib.cprop(bp, "Sign", "WorldSize", "34.0")
    hmlib.cprop(bp, "Sign", "Text", 'NSLOCTEXT("Hollowmere", "ShopSign", "MIRA\'S GOODS")')
    hmlib.cprop(bp, "Sign", "TextRenderColor", "(R=255,G=220,B=120,A=255)")
    # board: front edge of the stall (+X faces the square), 3.4 m to the side
    hmlib.cprop(bp, "HoursPost", "StaticMesh", "/Engine/BasicShapes/Cube.Cube")
    hmlib.cprop(bp, "HoursPost", "RelativeLocation", "(X=180,Y=360,Z=60)")
    hmlib.cprop(bp, "HoursPost", "RelativeScale3D", "(X=0.12,Y=0.12,Z=1.2)")
    hmlib.cprop(bp, "HoursPost", "OverrideMaterials", "(/Game/Hollowmere/Materials/MI_Wood.MI_Wood)")
    hmlib.cprop(bp, "HoursBoard", "StaticMesh", "/Engine/BasicShapes/Cube.Cube")
    hmlib.cprop(bp, "HoursBoard", "RelativeLocation", "(X=180,Y=360,Z=185)")
    hmlib.cprop(bp, "HoursBoard", "RelativeScale3D", "(X=0.08,Y=2.3,Z=1.45)")
    hmlib.cprop(bp, "HoursBoard", "OverrideMaterials", "(/Game/Hollowmere/Materials/MI_Wood.MI_Wood)")
    hmlib.cprop(bp, "HoursText", "RelativeLocation", "(X=186,Y=360,Z=185)")
    hmlib.cprop(bp, "HoursText", "HorizontalAlignment", "EHTA_Center")
    hmlib.cprop(bp, "HoursText", "VerticalAlignment", "EVRTA_TextCenter")
    hmlib.cprop(bp, "HoursText", "WorldSize", "22.0")
    hmlib.cprop(bp, "HoursText", "TextRenderColor", "(R=255,G=235,B=190,A=255)")
    hmlib.cprop(bp, "HoursText", "Text", 'NSLOCTEXT("Hollowmere", "ShopHours", "MIRA\'S WORKING HOURS")')


SHOP_JOBS = [
    shop_defaults,
    EG(SHOP, """(event EventBeginPlay
  (CallFunction|Init))"""),

    F(SHOP, "Init", """(fn Init ()
  (set! TOD (Actor|GetActorOfClass :ActorClass "$TOD_C"))
  (bind mira (Actor|GetActorOfClass :ActorClass "$MIRA_C"))
  (set! Vendor mira)
  (Class|BPMira|LinkShop :self mira :S self)
  (set! RowNames (DataTable|GetDataTableRowNames :Table "$DT_ITEMS"))
  (CallFunction|Restock)
  (set! RestockDay (Class|BPTimeOfDay|GetDay :self @TOD))
  (CallFunction|PlaceVendor)
  (CallFunction|UpdateSign)
  (CallFunction|UpdatePanel)
  (Utilities|Time|SetTimerbyFunctionName :Object self :FunctionName "HourCheck" :Time 1.0 :bLooping true))"""),

    # if the game starts in Mira's working time, she starts at her stall (otherwise she walks there on schedule).
    # Kept in its own function: an IsValid branch inside Init ended Init's exec chain, so the sign and timer never ran.
    F(SHOP, "PlaceVendor", """(fn PlaceVendor ()
  (bind h0 (Class|BPTimeOfDay|GetHours :self @TOD))
  (if (not (and (>= h0 (- T.ShopOpenHour T.ShopCommuteLead)) (< h0 T.ShopCloseHour)))
    (return))
  (bind ws (Class|BPVillager|GetWorkSpot :self @Vendor))
  (Utilities|IsValid ws
    (:"Is Valid"
      (Transformation|Teleport :self @Vendor :DestLocation (+ (Transformation|GetActorLocation :self ws) (Math|Vector|MakeVector 0.0 0.0 10.0))
         :DestRotation (Transformation|GetActorRotation :self ws)))
    (:"Is Not Valid")))"""),

    F(SHOP, "Restock", """(fn Restock ()
  (Utilities|Array|Clear @Stock)
  (for rn @RowNames
    (bind row (Utilities|GetDataTableRow :DataTable "$DT_ITEMS" :RowName rn)
      (:then
        (bind (nm icon price start locked heal desc) (Utilities|Struct|BreakFShopItem row))
        (Utilities|Array|Add @Stock start))
      (:RowNotFound
        (Utilities|Array|Add @Stock 0)))))"""),

    # once per game day, the first check at or after ShopRestockHour (also right after a long time skip)
    F(SHOP, "HourCheck", """(fn HourCheck ()
  (bind day (Class|BPTimeOfDay|GetDay :self @TOD))
  (bind h (Math|Float|Floor (Class|BPTimeOfDay|GetHours :self @TOD)))
  (if (and (!= day @RestockDay) (>= h T.ShopRestockHour))
    (set! RestockDay day)
    (CallFunction|Restock))
  (CallFunction|UpdateSign)
  (CallFunction|UpdatePanel))"""),

    F(SHOP, "IsOpen", """(fn IsOpen ()
  (bind h (Class|BPTimeOfDay|GetHours :self @TOD))
  (return (and (>= h T.ShopOpenHour) (< h T.ShopCloseHour))))"""),

    F(SHOP, "VendorReady", """(fn VendorReady ()
  (if (not (CallFunction|IsOpen))
    (return false))
  (Utilities|IsValid @Vendor
    (:"Is Valid"
      (bind d (Math|Vector|Distance2D(Vector) (Transformation|GetActorLocation :self @Vendor) (Transformation|GetActorLocation)))
      (return (< d $VRANGE)))
    (:"Is Not Valid"
      (return false))))"""),

    F(SHOP, "ItemInfo", """(fn ItemInfo (Index)
  (bind rn (Utilities|Array|Get(acopy) @RowNames Index))
  (bind row (Utilities|GetDataTableRow :DataTable "$DT_ITEMS" :RowName rn)
    (:then
      (bind (nm icon price start locked heal desc) (Utilities|Struct|BreakFShopItem row))
      (bind left (Utilities|Array|Get(acopy) @Stock Index))
      (return nm price left (and locked (not @bEmberUnlocked)) desc))
    (:RowNotFound
      (return "" 0 0 true ""))))"""),

    F(SHOP, "Buy", """(fn Buy (P Index)
  (bind ready (CallFunction|VendorReady))
  (if (not ready)
    (return false "Mira is not at her stall."))
  (bind (nm price left locked desc) (CallFunction|ItemInfo :Index Index))
  (if locked
    (return false "Mira keeps that one locked away... for now."))
  (if (<= left 0)
    (return false (Utilities|Text|ToText(String) (Utilities|String|Append "Sold out. Mira restocks at "
        (Utilities|String|Append (Utilities|String|ToString(Text) (Utilities|Text|ToText(Integer) T.ShopRestockHour :MinimumIntegralDigits 2)) ":00.")))))
  (if (< (Class|BPPlayer|GetGold :self P) price)
    (CallFunction|VendorSay :EventName "Bark.Shop.NotEnoughGold")
    (return false "Not enough gold."))
  (Utilities|Array|SetArrayElem @Stock Index (- left 1))
  (Class|BPPlayer|AddGold :self P :Amount (- 0 price))
  (Class|BPPlayer|AddItem :self P :Index Index :Delta 1)
  (if (== Index $EMBER)
    (CallFunction|VendorSay :EventName "Bark.Shop.Ember")
    (else
      (CallFunction|VendorSay :EventName "Bark.Shop.Buy")))
  (bind msg (Utilities|Text|ToText(String) (Utilities|String|Append "Bought " (Utilities|String|Append (Utilities|String|ToString(Text) nm)
      (Utilities|String|Append " for " (Utilities|String|Append (Utilities|String|ToString(Integer) price) " gold."))))))
  (return true msg))"""),

    F(SHOP, "Sell", """(fn Sell (P Index)
  (bind ready (CallFunction|VendorReady))
  (if (not ready)
    (return false "Mira is not at her stall."))
  (bind owned (Class|BPPlayer|ItemCount :self P :Index Index))
  (if (<= owned 0)
    (return false "You have none of those to sell."))
  (bind (nm price left locked desc) (CallFunction|ItemInfo :Index Index))
  (bind gain (Math|Float|Floor (* T.ShopSellFactor price)))
  (Utilities|Array|SetArrayElem @Stock Index (+ left 1))
  (Class|BPPlayer|AddItem :self P :Index Index :Delta -1)
  (Class|BPPlayer|AddGold :self P :Amount gain)
  (CallFunction|VendorSay :EventName "Bark.Shop.Sell")
  (bind msg (Utilities|Text|ToText(String) (Utilities|String|Append "Sold " (Utilities|String|Append (Utilities|String|ToString(Text) nm)
      (Utilities|String|Append " for " (Utilities|String|Append (Utilities|String|ToString(Integer) gain) " gold."))))))
  (return true msg))"""),

    F(SHOP, "VendorSay", """(fn VendorSay (EventName)
  (Utilities|IsValid @Vendor
    (:"Is Valid"
      (Class|BPHMCharacter|Say :self @Vendor :EventName EventName :Cooldown 1.5))
    (:"Is Not Valid")))"""),

    F(SHOP, "UnlockLocked", """(fn UnlockLocked ()
  (set! bEmberUnlocked true))"""),

    # the sign only changes when the open state changes (SignState -1 = not drawn yet).
    # TextRender SetText takes the text by reference, so a literal has to come from MakeLiteralText
    F(SHOP, "UpdateSign", """(fn UpdateSign ()
  (bind open (CallFunction|IsOpen))
  (bind ready (CallFunction|VendorReady))
  (bind s (select open (select ready 1 2) 0))
  (if (== s @SignState)
    (return))
  (set! SignState s)
  (if (== s 1)
    (Rendering|Components|TextRender|SetText :self @Sign :Value (Utilities|Text|MakeLiteralText :Value "MIRA'S GOODS<br>OPEN"))
    (Rendering|Components|TextRender|SetTextRenderColor :self @Sign :Value (Utilities|Struct|MakeColor :R 120 :G 255 :B 120 :A 255))
    (return))
  (if (== s 2)
    (Rendering|Components|TextRender|SetText :self @Sign :Value (Utilities|Text|MakeLiteralText :Value "MIRA'S GOODS<br>BACK SOON"))
    (Rendering|Components|TextRender|SetTextRenderColor :self @Sign :Value (Utilities|Struct|MakeColor :R 255 :G 200 :B 80 :A 255))
    (return))
  (Rendering|Components|TextRender|SetText :self @Sign :Value (Utilities|Text|MakeLiteralText :Value "MIRA'S GOODS<br>CLOSED"))
  (Rendering|Components|TextRender|SetTextRenderColor :self @Sign :Value (Utilities|Struct|MakeColor :R 255 :G 90 :B 70 :A 255)))"""),

    # the board beside the stall: working hours from DA_AITuning, the game clock and the state
    F(SHOP, "UpdatePanel", """(fn UpdatePanel ()
  (bind h (Class|BPTimeOfDay|GetHours :self @TOD))
  (bind hh (Math|Float|Floor h))
  (bind mm (Math|Float|Floor (* (- h hh) 60.0)))
  (bind hs (Utilities|String|ToString(Text) (Utilities|Text|ToText(Integer) hh :MinimumIntegralDigits 2)))
  (bind ms (Utilities|String|ToString(Text) (Utilities|Text|ToText(Integer) mm :MinimumIntegralDigits 2)))
  (bind o (Utilities|String|ToString(Text) (Utilities|Text|ToText(Integer) (Math|Float|Floor T.ShopOpenHour) :MinimumIntegralDigits 2)))
  (bind c (Utilities|String|ToString(Text) (Utilities|Text|ToText(Integer) (Math|Float|Floor T.ShopCloseHour) :MinimumIntegralDigits 2)))
  (bind open (CallFunction|IsOpen))
  (bind ready (CallFunction|VendorReady))
  (bind st (select open (select ready "OPEN" "OPEN - Mira will be right back") "CLOSED"))
  (bind line1 (Utilities|String|Append "MIRA'S WORKING HOURS<br>" (Utilities|String|Append o (Utilities|String|Append ":00 - " (Utilities|String|Append c ":00<br>")))))
  (bind line2 (Utilities|String|Append "Now " (Utilities|String|Append hs (Utilities|String|Append ":" (Utilities|String|Append ms (Utilities|String|Append "<br>" st))))))
  (Rendering|Components|TextRender|SetText :self @HoursText :Value (Utilities|Text|ToText(String) (Utilities|String|Append line1 line2))))"""),
    CMP(SHOP),
]


# ----------------------------------------------------------------------------- widgets
UI_JOBS = [
    F(ROW_UI, "SetRow", """(fn SetRow (Label Price Left Owned Selected Locked)
  (Widget|SetText(Text) :self @WBP_ShopRow:NameT :InText Label)
  (Widget|SetText(Text) :self @WBP_ShopRow:PriceT :InText (Utilities|Text|ToText(String) (Utilities|String|Append (Utilities|String|ToString(Integer) Price) " g")))
  (if Locked
    (Widget|SetText(Text) :self @WBP_ShopRow:StockT :InText "locked")
    (else
      (if (> Left 0)
        (Widget|SetText(Text) :self @WBP_ShopRow:StockT :InText (Utilities|Text|ToText(String) (Utilities|String|Append "stock " (Utilities|String|ToString(Integer) Left))))
        (else
          (Widget|SetText(Text) :self @WBP_ShopRow:StockT :InText "sold out")))))
  (Widget|SetText(Text) :self @WBP_ShopRow:OwnedT :InText (Utilities|Text|ToText(String) (Utilities|String|Append "you have " (Utilities|String|ToString(Integer) Owned))))
  (bind tc (select Locked (Utilities|Struct|MakeLinearColor :R 0.5 :G 0.5 :B 0.5 :A 1.0) (Utilities|Struct|MakeLinearColor :R 1.0 :G 1.0 :B 1.0 :A 1.0)))
  (Class|Text|SetColorandOpacity :self @WBP_ShopRow:NameT :ColorAndOpacity (Utilities|Struct|MakeSlateColor :SpecifiedColor tc))
  (if Selected
    (Appearance|SetBrushColor :self @WBP_ShopRow:Bg :InBrushColor (Utilities|Struct|MakeLinearColor :R 0.75 :G 0.52 :B 0.12 :A 0.9))
    (else
      (Appearance|SetBrushColor :self @WBP_ShopRow:Bg :InBrushColor (Utilities|Struct|MakeLinearColor :R 0.06 :G 0.06 :B 0.07 :A 0.6)))))"""),
    CMP(ROW_UI),

    F(SHOP_UI, "Init", """(fn Init (P S)
  (set! Player P)
  (set! Shop S)
  (set! Sel 0)
  (Widget|Panel|ClearChildren :self @WBP_Shop:Rows)
  (Utilities|Array|Clear @RowWidgets)
  (bind n (Utilities|Array|Length (Class|BPShop|GetRowNames :self S)))
  (for i (range n)
    (bind r (UserInterface|CreateWidget :Class "$ROW_UI_C" :OwningPlayer (Game|GetPlayerController :PlayerIndex 0)))
    (Widget|Panel|AddChild :self @WBP_Shop:Rows :Content r)
    (Utilities|Array|Add @RowWidgets r))
  (bind o (Utilities|String|ToString(Text) (Utilities|Text|ToText(Integer) (Math|Float|Floor T.ShopOpenHour) :MinimumIntegralDigits 2)))
  (bind c (Utilities|String|ToString(Text) (Utilities|Text|ToText(Integer) (Math|Float|Floor T.ShopCloseHour) :MinimumIntegralDigits 2)))
  (bind pct (Utilities|String|ToString(Integer) (Math|Float|Round (* T.ShopSellFactor 100.0))))
  (Widget|SetText(Text) :self @WBP_Shop:SubT :InText (Utilities|Text|ToText(String) (Utilities|String|Append "Open " (Utilities|String|Append o
      (Utilities|String|Append ":00 - " (Utilities|String|Append c (Utilities|String|Append ":00.     Mira buys back at " (Utilities|String|Append pct "% of the price."))))))))
  (CallFunction|SetMsg :Msg "" :Good true))"""),

    F(SHOP_UI, "Refresh", """(fn Refresh ()
  (Widget|SetText(Text) :self @WBP_Shop:GoldT :InText (Utilities|Text|ToText(String) (Utilities|String|Append "Your gold:  " (Utilities|String|ToString(Integer) (Class|BPPlayer|GetGold :self @Player)))))
  (bind n (Utilities|Array|Length @RowWidgets))
  (for i (range n)
    (bind (nm price left locked desc) (Class|BPShop|ItemInfo :self @Shop :Index i))
    (bind owned (Class|BPPlayer|ItemCount :self @Player :Index i))
    (Class|WBPShopRow|SetRow :self (Utilities|Array|Get(acopy) @RowWidgets i) :Label nm :Price price :Left left :Owned owned :Selected (== i @Sel) :Locked locked)
    (if (== i @Sel)
      (Widget|SetText(Text) :self @WBP_Shop:InfoT :InText desc))))"""),

    F(SHOP_UI, "MoveSel", """(fn MoveSel (Delta)
  (bind n (Utilities|Array|Length @RowWidgets))
  (if (<= n 0)
    (return))
  (set! Sel (Math|Integer|Clamp(Integer) :Value (+ @Sel Delta) :Min 0 :Max (- n 1)))
  (CallFunction|SetMsg :Msg "" :Good true)
  (CallFunction|Refresh))"""),

    F(SHOP_UI, "DoBuy", """(fn DoBuy ()
  (bind (ok msg) (Class|BPShop|Buy :self @Shop :P @Player :Index @Sel))
  (CallFunction|SetMsg :Msg msg :Good ok)
  (CallFunction|Refresh))"""),

    F(SHOP_UI, "DoSell", """(fn DoSell ()
  (bind (ok msg) (Class|BPShop|Sell :self @Shop :P @Player :Index @Sel))
  (CallFunction|SetMsg :Msg msg :Good ok)
  (CallFunction|Refresh))"""),

    F(SHOP_UI, "SetMsg", """(fn SetMsg (Msg Good)
  (Widget|SetText(Text) :self @WBP_Shop:MsgT :InText Msg)
  (bind c (select Good (Utilities|Struct|MakeLinearColor :R 0.6 :G 1.0 :B 0.6 :A 1.0) (Utilities|Struct|MakeLinearColor :R 1.0 :G 0.55 :B 0.45 :A 1.0)))
  (Class|Text|SetColorandOpacity :self @WBP_Shop:MsgT :ColorAndOpacity (Utilities|Struct|MakeSlateColor :SpecifiedColor c)))"""),
    CMP(SHOP_UI),
]


# ----------------------------------------------------------------------------- player hooks
PLAYER_JOBS = [
    # IsValid is a macro with two exec outputs, so it sits alone at the end of this small helper
    F(PLAYER, "HasShop", """(fn HasShop ()
  (Utilities|IsValid @Shop
    (:"Is Valid"
      (return true))
    (:"Is Not Valid"
      (set! Shop (Actor|GetActorOfClass :ActorClass "$SHOP_C"))
      (return false))))"""),

    F(PLAYER, "NearShop", """(fn NearShop ()
  (bind d (Math|Vector|Distance2D(Vector) (Transformation|GetActorLocation) (Transformation|GetActorLocation :self @Shop)))
  (return (< d T.ShopInteractRange)))"""),

    F(PLAYER, "AddItem", """(fn AddItem (Index Delta)
  (if (and (>= Index 0) (< Index (Utilities|Array|Length @ItemCounts)))
    (Utilities|Array|SetArrayElem @ItemCounts Index (Math|Integer|Max(Integer) (+ (Utilities|Array|Get(acopy) @ItemCounts Index) Delta) 0))))"""),

    F(PLAYER, "ItemCount", """(fn ItemCount (Index)
  (if (and (>= Index 0) (< Index (Utilities|Array|Length @ItemCounts)))
    (return (Utilities|Array|Get(acopy) @ItemCounts Index)))
  (return 0))"""),

    F(PLAYER, "OpenShop", """(fn OpenShop ()
  (if @bShopOpen
    (return))
  (if (not @bShopUIMade)
    (set! ShopUI (UserInterface|CreateWidget :Class "$SHOP_UI_C" :OwningPlayer (Game|GetPlayerController :PlayerIndex 0)))
    (Class|WBPShop|Init :self @ShopUI :P self :S @Shop)
    (set! bShopUIMade true))
  (UserInterface|Viewport|AddtoViewport :self @ShopUI :ZOrder 10)
  (set! bShopOpen true)
  (set! PromptMsg "")
  (Class|WBPShop|Refresh :self @ShopUI))"""),

    F(PLAYER, "CloseShop", """(fn CloseShop ()
  (if (not @bShopOpen)
    (return))
  (Widget|RemovefromParent :self @ShopUI)
  (set! bShopOpen false))"""),

    F(PLAYER, "InInteract", """(fn InInteract ()
  (if @bDead
    (return))
  (if @bShopOpen
    (CallFunction|CloseShop)
    (return))
  (bind has (CallFunction|HasShop))
  (if (not has)
    (return))
  (bind near (CallFunction|NearShop))
  (if (not near)
    (return))
  (bind ready (Class|BPShop|VendorReady :self @Shop))
  (if ready
    (CallFunction|OpenShop)
    (Class|BPShop|VendorSay :self @Shop :EventName "Bark.Shop.Welcome")
    (return))
  (if (Class|BPShop|IsOpen :self @Shop)
    (CallFunction|Toast :Msg "Mira is not at her stall right now." :Seconds 2.5)
    (return))
  (Class|BPShop|VendorSay :self @Shop :EventName "Bark.Shop.Closed")
  (CallFunction|Toast :Msg (Utilities|Text|ToText(String) (Utilities|String|Append "Mira's Goods is closed. It opens at "
      (Utilities|String|Append (Utilities|String|ToString(Text) (Utilities|Text|ToText(Integer) (Math|Float|Floor T.ShopOpenHour) :MinimumIntegralDigits 2)) ":00.")))
    :Seconds 2.5))"""),

    F(PLAYER, "InUI", """(fn InUI (Code)
  (if (not @bShopOpen)
    (return))
  (if (== Code 0)
    (Class|WBPShop|MoveSel :self @ShopUI :Delta -1))
  (if (== Code 1)
    (Class|WBPShop|MoveSel :self @ShopUI :Delta 1))
  (if (== Code 2)
    (Class|WBPShop|DoBuy :self @ShopUI))
  (if (== Code 3)
    (Class|WBPShop|DoSell :self @ShopUI))
  (if (== Code 4)
    (CallFunction|CloseShop)))"""),

    # the prompt is the shop's only HUD prompt; the open shop closes itself when Mira leaves or closing time comes
    F(PLAYER, "UpdatePrompt", """(fn UpdatePrompt ()
  (bind has (CallFunction|HasShop))
  (if (not has)
    (return))
  (bind near (CallFunction|NearShop))
  (bind ready (Class|BPShop|VendorReady :self @Shop))
  (if @bShopOpen
    (if (not (and near ready))
      (CallFunction|CloseShop)
      (CallFunction|Toast :Msg "Mira closed the stall." :Seconds 2.0))
    (return))
  (if near
    (if ready
      (set! PromptMsg "[E]  Trade with Mira")
      (else
        (set! PromptMsg "Mira's Goods  -  closed")))
    (else
      (set! PromptMsg ""))))"""),

    O(PLAYER, "OnTick", """(fn OnTick (Dt)
  (CallFunction|UpdatePrompt))"""),
    CMP(PLAYER),
]


# ----------------------------------------------------------------------------- Mira
MIRA_JOBS = [
    F(MIRA, "LinkShop", """(fn LinkShop (S)
  (set! Shop S)
  (set! bHasShop true))"""),

    O(MIRA, "GreetEvent", """(fn GreetEvent (Dist)
  (if (not @bHasShop)
    (return "Bark.Greet" (< Dist T.GreetRange)))
  (bind ready (Class|BPShop|VendorReady :self @Shop))
  (if ready
    (return "Bark.Shop.Welcome" (< Dist T.GreetRange)))
  (if (Class|BPShop|IsOpen :self @Shop)
    (return "Bark.Greet" (< Dist T.GreetRange)))
  (return "Bark.Shop.Closed" (< Dist T.ShopClosedBarkRange)))"""),
    CMP(MIRA),
]


# ----------------------------------------------------------------------------- placement
def place():
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if a.get_actor_label() == SHOP_LABEL:
            eas.destroy_actor(a)
    cx, cy = STALL
    yaw = math.degrees(math.atan2(SQUARE[1] - cy, SQUARE[0] - cx))
    z = hm_world.height(cx, cy) * 100.0
    a = eas.spawn_actor_from_class(hmlib.resolve_class(SHOP_C), unreal.Vector(cx * 100.0, cy * 100.0, z),
                                   unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw))
    a.set_actor_label(SHOP_LABEL)
    a.set_folder_path("World/Village/Stall")
    sign = a.get_component_by_class(unreal.TextRenderComponent)
    root = a.get_editor_property("root_component")
    print("shop at", a.get_actor_location(), "yaw %.1f" % yaw, "root", root.get_name() if root else None,
          "sign", sign.get_world_location() if sign else None)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()


STEPS = {
    "assets": [make_assets],
    "sigs": [sig_row, sig_shop, sig_shop_ui, sig_player, sig_mira],
    "layout": [row_layout, CMP(ROW_UI), shop_layout, CMP(SHOP_UI)],
    "shop": SHOP_JOBS,
    "ui": UI_JOBS,
    "player": PLAYER_JOBS,
    "mira": MIRA_JOBS,
    "place": [place],
}

hmlib.run_steps(STEPS, list(globals().get("HM_STEPS") or []))
