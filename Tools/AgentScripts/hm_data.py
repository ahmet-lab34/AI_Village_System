"""Hollowmere data definitions (pure Python, no unreal import).

Single source for: gameplay tags, enums, structs, DA_AITuning fields, DT_Barks rows, DT_Items rows.
Used by 01_data.py (inside the editor) and by tools that print the tuning table for ai_design.md.
"""

ROOT = "/Game/Hollowmere"
DATA = ROOT + "/Data"
ICONS = ROOT + "/UI/Icons"

# ----------------------------------------------------------------------------- gameplay tags
TAGS = [
    # AI states (mirrored on pawns so the Gameplay Debugger / Visual Logger can show them)
    "AI.State.Patrol", "AI.State.Suspicious", "AI.State.Investigate", "AI.State.Combat",
    "AI.State.Search", "AI.State.Return", "AI.State.Retreat",
    "AI.Villager.Work", "AI.Villager.Market", "AI.Villager.Inn", "AI.Villager.Home", "AI.Villager.Flee",
    "AI.Rook.Follow", "AI.Rook.Stay", "AI.Rook.Attack", "AI.Rook.StepAside", "AI.Rook.Teleport",
    "AI.Boss.Phase1", "AI.Boss.Phase2", "AI.Boss.Phase3", "AI.Boss.Stunned", "AI.Boss.Enraged", "AI.Boss.PhaseShift",
    # bark events (DT_Barks.Event)
    "Bark.Greet", "Bark.Flee", "Bark.Safe", "Bark.Work", "Bark.Market", "Bark.Inn", "Bark.Home",
    "Bark.Villager.WokenUp",
    "Bark.Shop.Welcome", "Bark.Shop.Buy", "Bark.Shop.Sell", "Bark.Shop.NotEnoughGold",
    "Bark.Shop.Closed", "Bark.Shop.Ember",
    "Bark.Rook.EnterVillage", "Bark.Rook.PlayerLowHP", "Bark.Rook.Kill", "Bark.Rook.SeeBoss",
    "Bark.Rook.SeeBandits", "Bark.Rook.Heal", "Bark.Rook.CmdFollow", "Bark.Rook.CmdStay",
    "Bark.Rook.CmdAttack", "Bark.Rook.Night", "Bark.Rook.Morning", "Bark.Rook.CatchUp",
    "Bark.Bandit.Suspicious", "Bark.Bandit.Investigate", "Bark.Bandit.Combat", "Bark.Bandit.Search",
    "Bark.Bandit.Return", "Bark.Bandit.Retreat", "Bark.Bandit.Alert", "Bark.Bandit.Hit",
    "Bark.Boss.Intro", "Bark.Boss.Phase2", "Bark.Boss.Enrage", "Bark.Boss.Summon", "Bark.Boss.Charge",
    "Bark.Boss.Stunned", "Bark.Boss.Death",
    # smart object activity tags
    "SO.Field", "SO.Anvil", "SO.Well", "SO.Market", "SO.Inn",
    # noise tags (AISense_Hearing uses the leaf as FName tag)
    "Noise.Combat", "Noise.Alert",
]

# ----------------------------------------------------------------------------- enums
ENUMS = {
    "E_AlertState": ["Patrol", "Suspicious", "Investigate", "Combat", "Search", "Return", "Retreat"],
    "E_VillagerActivity": ["Work", "Market", "Inn", "Home", "Flee"],
    "E_VillagerJob": ["Farmer", "Smith", "WaterCarrier", "Vendor"],
    "E_RookCommand": ["Follow", "Stay", "Attack"],
}

# ----------------------------------------------------------------------------- structs
# (name, type, default)
STRUCTS = {
    "F_Bark": [("Speaker", "FName", ""), ("Event", "FGameplayTag", ""), ("Text", "FText", "")],
    "F_ShopItem": [("ItemName", "FText", ""), ("Icon", "UTexture2D", ""), ("BuyPrice", "int32", "0"),
                   ("StartStock", "int32", "0"), ("Locked", "bool", "false"), ("HealAmount", "float", "0"),
                   ("Description", "FText", "")],
    "F_SubtitleLine": [("Speaker", "FText", ""), ("Color", "FLinearColor", ""), ("Line", "FText", ""),
                       ("Opacity", "float", "1.0")],
}

# ----------------------------------------------------------------------------- DA_AITuning
# (category, variable, type, value)   type: float | int
TUNING = [
    ("Time", "DayLengthSeconds", "float", 720), ("Time", "StartHour", "float", 7.5),
    ("Time", "NightStartHour", "float", 20), ("Time", "NightEndHour", "float", 6),

    ("Villager", "VillagerWalkSpeed", "float", 160), ("Villager", "VillagerRunSpeed", "float", 450),
    ("Villager", "LookAtRange", "float", 400), ("Villager", "GreetRange", "float", 600),
    ("Villager", "GreetCooldown", "float", 30), ("Villager", "CombatHearingRange", "float", 2500),
    ("Villager", "QuietTimeToReturn", "float", 30),
    # schedule bands (game hours): Home < WorkStart <= Work < MarketStart <= Market < MarketEnd <= Work
    # < InnStart <= Inn < HomeStart <= Home. Mira (Vendor) works ShopOpenHour..ShopCloseHour instead.
    ("Villager", "WorkStartHour", "float", 6), ("Villager", "MarketStartHour", "float", 12),
    # home at nightfall (NightStartHour), each villager in their own house; the inn is the evening before it
    ("Villager", "MarketEndHour", "float", 14), ("Villager", "InnStartHour", "float", 18),
    ("Villager", "HomeStartHour", "float", 20),
    # night at home: asleep on the floor within SleepRadius of the home spot; a player jumping within
    # WakeRange wakes the villager for WakeTime seconds (one complaint every WokenBarkCooldown)
    ("Villager", "VillagerSleepRadius", "float", 200), ("Villager", "VillagerWakeRange", "float", 450),
    ("Villager", "VillagerWakeTime", "float", 12), ("Villager", "VillagerWokenBarkCooldown", "float", 4),
    ("Villager", "SlotUseTime", "float", 40), ("Villager", "SmartObjectSearchRadius", "float", 4000),
    # AI LOD: an unseen villager far from the player and from its destination is moved there at once
    ("Villager", "CatchUpDistance", "float", 6000), ("Villager", "CatchUpPlayerDistance", "float", 4000),

    ("Subtitles", "SubLineDuration", "float", 3.5), ("Subtitles", "SubMaxLines", "int", 2),
    ("Subtitles", "SubRange", "float", 1500), ("Subtitles", "SubFullOpacityRange", "float", 500),
    ("Subtitles", "SubMinOpacity", "float", 0.35),

    ("Shop", "ShopOpenHour", "float", 6), ("Shop", "ShopCloseHour", "float", 20),
    # game hours Mira leaves home before opening, so she is at the stall when the sign turns OPEN
    ("Shop", "ShopCommuteLead", "float", 1.0),
    ("Shop", "ShopRestockHour", "int", 6), ("Shop", "ShopSellFactor", "float", 0.5),
    ("Shop", "StartGold", "int", 120), ("Shop", "ShopInteractRange", "float", 300),
    ("Shop", "ShopClosedBarkRange", "float", 500),

    ("Rook", "RookFollowMin", "float", 250), ("Rook", "RookFollowMax", "float", 500),
    ("Rook", "RookFollowRequery", "float", 0.5), ("Rook", "RookSprintDistance", "float", 1200),
    ("Rook", "RookTeleportDistance", "float", 4000), ("Rook", "RookTeleportBehindCamera", "float", 700),
    ("Rook", "RookWalkSpeed", "float", 450), ("Rook", "RookSprintSpeed", "float", 750),
    ("Rook", "RookAssistMin", "float", 300), ("Rook", "RookAssistMax", "float", 600),
    ("Rook", "RookAttackDamage", "float", 8), ("Rook", "RookAttackCooldown", "float", 1.5),
    ("Rook", "RookHealThreshold", "float", 0.3), ("Rook", "RookHealCooldown", "float", 60),
    ("Rook", "RookHealAmount", "float", 40), ("Rook", "RookStepAsideTrigger", "float", 150),
    ("Rook", "RookStepAsideDistance", "float", 250), ("Rook", "RookBarkCooldown", "float", 6),
    ("Rook", "RookSightRadius", "float", 2500), ("Rook", "RookLoseSightRadius", "float", 3000),
    ("Rook", "RookHalfAngle", "float", 75),

    ("Bandit", "BanditSightRadius", "float", 1500), ("Bandit", "BanditLoseSightRadius", "float", 2000),
    ("Bandit", "BanditHalfAngle", "float", 70), ("Bandit", "BanditHearingRange", "float", 2000),
    ("Bandit", "BanditMaxAge", "float", 5), ("Bandit", "BanditSuspiciousTime", "float", 2),
    # close-range awareness: keep seeing a target that stays within AutoSee of where it was last seen (crowds block
    # the sight trace), and move the sight cone's apex back so a target beside the bandit is inside the cone
    ("Bandit", "BanditAutoSeeRange", "float", 400), ("Bandit", "BanditSightBackOffset", "float", 120),
    ("Bandit", "BanditSightNearClip", "float", 80),
    # a bandit this close to the player hiding in a bush finds them (any state)
    ("Bandit", "BanditBushDetectRange", "float", 300),
    ("Bandit", "BanditSearchTime", "float", 20), ("Bandit", "BanditSearchRadius", "float", 800),
    ("Bandit", "BanditMaxMeleeTokens", "int", 2), ("Bandit", "BanditMeleeRange", "float", 180),
    ("Bandit", "BanditMeleeDamage", "float", 10), ("Bandit", "BanditMeleeCooldown", "float", 1.2),
    ("Bandit", "BanditCircleMin", "float", 400), ("Bandit", "BanditCircleMax", "float", 700),
    ("Bandit", "BanditCoverRadius", "float", 1000), ("Bandit", "BanditCoverHoldTime", "float", 3),
    ("Bandit", "ArcherMin", "float", 1000), ("Bandit", "ArcherMax", "float", 1500),
    ("Bandit", "ArrowDamage", "float", 8), ("Bandit", "ArcherFireInterval", "float", 2),
    ("Bandit", "ArrowSpeed", "float", 2500), ("Bandit", "AlertNoiseRange", "float", 2000),
    ("Bandit", "RetreatHealthPct", "float", 0.2), ("Bandit", "RetreatAllyRadius", "float", 1000),
    ("Bandit", "BanditHP", "float", 60), ("Bandit", "ArcherHP", "float", 40),
    ("Bandit", "BanditPatrolSpeed", "float", 200), ("Bandit", "BanditCombatSpeed", "float", 450),
    ("Bandit", "BanditFleeMin", "float", 1000), ("Bandit", "BanditFleeMax", "float", 2000),

    ("Boss", "BossHP", "float", 600), ("Boss", "BossPhase2Pct", "float", 0.6),
    ("Boss", "BossPhase3Pct", "float", 0.3), ("Boss", "SlamRadius", "float", 400),
    ("Boss", "SlamTelegraph", "float", 0.8), ("Boss", "SlamDamage", "float", 25),
    ("Boss", "SlamCooldown", "float", 4), ("Boss", "ChargeSpeed", "float", 1400),
    ("Boss", "ChargeTelegraph", "float", 0.6), ("Boss", "ChargeMaxTime", "float", 2),
    ("Boss", "ChargeDamage", "float", 20), ("Boss", "StunTime", "float", 2),
    ("Boss", "VulnerableMultiplier", "float", 2), ("Boss", "ChargeCooldown", "float", 7),
    ("Boss", "ThrowMinRange", "float", 800), ("Boss", "ThrowDamage", "float", 15),
    ("Boss", "ThrowCooldown", "float", 5), ("Boss", "SummonCount", "int", 2),
    ("Boss", "EnrageSpeedMultiplier", "float", 1.25), ("Boss", "BossWalkSpeed", "float", 300),
    ("Boss", "BossRewardGold", "int", 250),
    # phase shift: scream, ground smash at SmashAt s, the player's screen blurs, the fight goes on at ShiftTime s
    ("Boss", "BossShiftTime", "float", 3.4), ("Boss", "BossShiftSmashAt", "float", 1.1),
    ("Boss", "BossShiftBlurTime", "float", 2.5), ("Boss", "BossShiftBlurStrength", "float", 10),
    ("Boss", "BossSightRadius", "float", 3500), ("Boss", "BossLoseSightRadius", "float", 4000),
    ("Boss", "BossHalfAngle", "float", 70),

    ("Player", "PlayerHP", "float", 100), ("Player", "PlayerWalkSpeed", "float", 500),
    ("Player", "PlayerSprintSpeed", "float", 2250), ("Player", "PlayerMeleeDamage", "float", 20),
    ("Player", "PlayerMeleeRange", "float", 200), ("Player", "PlayerMeleeCooldown", "float", 0.5),
    ("Player", "PlayerBoltDamage", "float", 15), ("Player", "PlayerBoltCooldown", "float", 0.6),
    ("Player", "CombatNoiseRange", "float", 2500),
    # speed multiplier while the player is not standing on a road piece (walk and sprint)
    ("Player", "PlayerOffRoadFactor", "float", 0.5),
    # seconds an enemy health bar stays up after a hit or after the enemy last saw the player
    ("Bandit", "EnemyHPBarTime", "float", 4.0),
    # name tags over NPCs are shown within this distance of the player (cm)
    ("Villager", "NameTagRange", "float", 2500),
    # NQF_PreferRoad (villagers, Mira, Rook): path cost per metre off-road and on the road. Asset data, written
    # by 04_world_bps.py "filter" (a nav query filter cannot read DA_AITuning at runtime)
    ("Villager", "NavOffRoadCost", "float", 8.0), ("Villager", "NavRoadCost", "float", 1.0),
]

# ----------------------------------------------------------------------------- DT_Barks
# (speaker, event tag, text) -> row names are generated as Speaker_EventLeaf_NN
_B = [
    ("Villager", "Bark.Greet", "Morning, traveller."),
    ("Villager", "Bark.Greet", "Mind the mud on the square."),
    ("Villager", "Bark.Greet", "Safe roads to you."),
    ("Villager", "Bark.Greet", "Another grey day in Hollowmere."),
    ("Villager", "Bark.Flee", "Fighting! Everyone inside!"),
    ("Villager", "Bark.Flee", "Bandits! Run!"),
    ("Villager", "Bark.Flee", "Not again... home, now!"),
    ("Villager", "Bark.Safe", "I think it's over."),
    ("Villager", "Bark.Safe", "Quiet again. Back to it."),
    ("Villager", "Bark.Work", "These fields won't tend themselves."),
    ("Villager", "Bark.Work", "Back to work, then."),
    ("Villager", "Bark.Market", "Time for a bite on the square."),
    ("Villager", "Bark.Inn", "An ale sounds about right."),
    ("Villager", "Bark.Home", "Long day. Off to bed."),
    ("Villager", "Bark.Villager.WokenUp", "Hey man, it is the middle of the night, go sleep."),
    ("Villager", "Bark.Villager.WokenUp", "Some of us work at dawn, you know."),
    ("Villager", "Bark.Villager.WokenUp", "Stop that racket and go to bed!"),
    ("Villager", "Bark.Villager.WokenUp", "Who jumps around in a house at this hour?"),
    ("Mira", "Bark.Villager.WokenUp", "Hey man, it is the middle of the night, go sleep."),
    ("Mira", "Bark.Villager.WokenUp", "The shop opens at six. Let me sleep!"),

    ("Mira", "Bark.Shop.Welcome", "Welcome to Mira's Goods!"),
    ("Mira", "Bark.Shop.Welcome", "Looking for something?"),
    ("Mira", "Bark.Shop.Buy", "A fine choice."),
    ("Mira", "Bark.Shop.Buy", "Pleasure doing business."),
    ("Mira", "Bark.Shop.Sell", "I can find a use for that."),
    ("Mira", "Bark.Shop.NotEnoughGold", "You're short on coin, friend."),
    ("Mira", "Bark.Shop.Closed", "We're closed. Come back at six in the morning."),
    ("Mira", "Bark.Shop.Closed", "Shop's shut for the night."),
    ("Mira", "Bark.Shop.Ember", "The Warden's ember... you really did it."),

    ("Rook", "Bark.Rook.EnterVillage", "Hollowmere. Smells like bread and wet dogs."),
    ("Rook", "Bark.Rook.PlayerLowHP", "You're bleeding badly. Hold on!"),
    ("Rook", "Bark.Rook.Kill", "One less bandit."),
    ("Rook", "Bark.Rook.Kill", "Down they go."),
    ("Rook", "Bark.Rook.SeeBoss", "That's the Warden. Watch its charge."),
    ("Rook", "Bark.Rook.SeeBandits", "Bandits ahead."),
    ("Rook", "Bark.Rook.Heal", "Here, drink this."),
    ("Rook", "Bark.Rook.CmdFollow", "Right behind you."),
    ("Rook", "Bark.Rook.CmdStay", "I'll hold here."),
    ("Rook", "Bark.Rook.CmdAttack", "On your target!"),
    ("Rook", "Bark.Rook.Night", "It's getting dark. Stay close."),
    ("Rook", "Bark.Rook.Morning", "Sun's up. Let's move."),
    ("Rook", "Bark.Rook.CatchUp", "Wait up!"),

    ("Bandit", "Bark.Bandit.Suspicious", "Did you hear that?"),
    ("Bandit", "Bark.Bandit.Suspicious", "Huh? Who's there?"),
    ("Bandit", "Bark.Bandit.Investigate", "I'll take a look."),
    ("Bandit", "Bark.Bandit.Combat", "There! Get them!"),
    ("Bandit", "Bark.Bandit.Combat", "Over here, lads!"),
    ("Bandit", "Bark.Bandit.Search", "Where did they go?"),
    ("Bandit", "Bark.Bandit.Search", "Check behind the crates."),
    ("Bandit", "Bark.Bandit.Return", "Must've been the wind."),
    ("Bandit", "Bark.Bandit.Retreat", "I'm out of here!"),
    ("Bandit", "Bark.Bandit.Alert", "To arms!"),
    ("Bandit", "Bark.Bandit.Hit", "Argh!"),

    ("Warden", "Bark.Boss.Intro", "None leave the ruins."),
    ("Warden", "Bark.Boss.Phase2", "You test my patience."),
    ("Warden", "Bark.Boss.Enrage", "ENOUGH!"),
    ("Warden", "Bark.Boss.Summon", "Bandits! To me!"),
    ("Warden", "Bark.Boss.Charge", "Stand still!"),
    ("Warden", "Bark.Boss.Stunned", "Rrgh... the wall..."),
    ("Warden", "Bark.Boss.Death", "The ember... fades..."),
]


def bark_rows():
    rows, counts = [], {}
    for speaker, event, text in _B:
        leaf = event.split(".")[-1]
        k = (speaker, leaf)
        counts[k] = counts.get(k, 0) + 1
        rows.append({"Name": "{}_{}_{:02d}".format(speaker, leaf, counts[k]), "Speaker": speaker,
                     "Event": '(TagName="{}")'.format(event), "Text": text})
    return rows


# ----------------------------------------------------------------------------- DT_Items
# (row, name, icon, price, stock, locked, heal, description)
ITEMS = [
    ("Bread", "Bread", "T_Icon_Bread", 4, 10, False, 10, "Fresh from the oven. Restores a little health."),
    ("Apple", "Apple", "T_Icon_Apple", 2, 12, False, 5, "Crisp and sour."),
    ("Potion", "Healing Potion", "T_Icon_Potion", 25, 4, False, 40, "Restores 40 health."),
    ("Bandage", "Bandage", "T_Icon_Bandage", 8, 6, False, 15, "Stops the bleeding."),
    ("Torch", "Torch", "T_Icon_Torch", 6, 5, False, 0, "For the long nights."),
    ("Arrows", "Bundle of Arrows", "T_Icon_Arrows", 10, 8, False, 0, "Rook likes these."),
    ("Whetstone", "Whetstone", "T_Icon_Whetstone", 12, 3, False, 0, "Keeps a blade honest."),
    ("Oil", "Lantern Oil", "T_Icon_Oil", 5, 6, False, 0, "Smells of pine."),
    ("Ember", "Warden's Ember", "T_Icon_Ember", 200, 1, True, 0, "Still warm. Sold only after the Warden falls."),
]


def item_rows():
    return [{"Name": r, "ItemName": n, "Icon": "{0}/{1}.{1}".format(ICONS, ic), "BuyPrice": p, "StartStock": s,
             "Locked": lk, "HealAmount": float(h), "Description": d}
            for (r, n, ic, p, s, lk, h, d) in ITEMS]


def tuning_markdown():
    lines = ["| Group | Field | Value |", "|---|---|---|"]
    for cat, name, _t, val in TUNING:
        lines.append("| {} | {} | {} |".format(cat, name, val))
    return "\n".join(lines)


if __name__ == "__main__":
    print(len(TAGS), "tags,", len(TUNING), "tuning fields,", len(bark_rows()), "barks,", len(ITEMS), "items")
