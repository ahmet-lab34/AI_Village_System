# Hollowmere — AI Design (written before any AI asset)

DGD727 · Week 10 · Lab Task 07 · Unreal Engine 5.8 · built with an agent through MCP + VibeUE

> **Author:** <!-- FILL: Name Surname -->
> **My design intent, in my own words:** <!-- FILL: 3–6 sentences on what you want the player to feel in Hollowmere and why you chose these behaviours. This section must be yours. -->
>
> Sections 0–9 are the design as written before the first asset (first commit). **Section 10** records what changed while building and why, the tech map as built, and every DA_AITuning value.

---

## 0. Ground rules for this project

| Rule | How it is enforced |
|---|---|
| Design first | This file is the first commit in the repo. Every asset below is built from it. |
| Numbers in data | Every AI number lives in **DA_AITuning** (class `PDA_AITuning`), barks in **DT_Barks**, shop items in **DT_Items**. Blueprints read `Tuning.*`; Behavior Tree waits/radii are bound to blackboard keys that the AIController fills from DA_AITuning on possess. Perception sense radii and EQS distances cannot be changed from Blueprint at runtime in UE 5.8, so `Tools/AgentScripts/sync_tuning.py` copies them from DA_AITuning into the AIController perception configs and the EQS assets (and reports any mismatch). |
| Readable AI | Every state change has a bark (subtitle) and a gameplay tag (`AI.State.*`) so the player — and the Gameplay Debugger — can read what the AI is thinking. |
| Fair AI | Telegraphs before big attacks, max 2 melee attackers (tokens), last-known-position instead of cheating, archers miss their first arrow. |
| Proof | A feature counts only if it is visible in the video or in a debugger screenshot. |

---

## 1. World + navigation + time

**Map (about 1 km × 1 km, landscape 1009×1009 vertices at 1 m).** Coordinates in metres, X = east, Y = south.

| Place | Centre (m) | Notes |
|---|---|---|
| Village | (-280, 180) | Market square, Mira's Goods shop, inn, 6 houses with doors, a well, an anvil |
| Farm | (0, 250) | 3 field plots (Smart Objects), a barn |
| Junction | (-120, 0) | Roads meet south of the bridge |
| Bridge | (-120, -80) | The ONLY river crossing (river runs east–west at Y = -80, 12 m wide, 4 m deep) |
| Forest road | (-120 → 200, -250) | Trees both sides, 2 bandit road patrols, the "Old Wall" ledge with the Nav Link |
| Bandit camp | (260, 80) | 5 bandits (4 melee + 1 archer on a tower), tents, crates and walls used as cover |
| Ruins | (300, -320) | On a 15 m hill, walled arena with a gate — The Warden |

**Navigation.**
- `NavigationSystemV1.bGenerateNavigationOnlyAroundNavigationInvokers = true`, RecastNavMesh `RuntimeGeneration = Dynamic`. One NavMeshBoundsVolume covers the valley; tiles are only built around actors that carry a **NavigationInvokerComponent** (every AI pawn: generation radius 30 m, removal radius 50 m).
- Roads are `BP_RoadSegment` actors carrying a NavModifierComponent with **NavArea_Road** (cost 0.5). Grass is NavArea_Default (cost 1.0).
- Villagers, Mira and Rook path with **`NQF_PreferRoad`** (their AIControllers' default navigation filter): grass costs **8** per metre, road **1** (`NavOffRoadCost` / `NavRoadCost`, written into the filter by `04_world_bps.py filter`). Both costs are at least 1, so the A* heuristic stays admissible; NavArea_Road's 0.5 alone barely changed the paths. Measured on the village → farm walk: 18 % of the path on road without the filter, 47 % with it. Bandits and the Warden keep the plain costs, so they chase the player directly.
- **Player:** half speed (`PlayerOffRoadFactor` 0.5, walk and sprint) while not standing on a road piece. After 0.3 s off the road, so the few spots where the ground pokes through a road piece don't make the player stutter. When the slowdown starts, a small note "Slowed because of grass" shows for 2.5 s above the subtitles.
- **Rook commands on screen:** keys 1 / 2 / 3 show "Rook's following" / "Rook stopped" / "Rook's attacking" in the centre for 1.5 s (besides the `Rook:` line in the top-left).
- River: NavArea_Null modifier over the water, so the bridge is the only crossing for AI; steep banks block the player.
- **Nav Link:** `NavLinkProxy` "OldWall_Drop" — a one-way 2.5 m drop from the Old Wall ledge down to the forest road. Road patrol B's route goes up the ramp, along the wall and to a waypoint below the front edge, so the shortest path is the drop and the AI really uses it.
- Doors, the bridge and the shop counter have `BP_NoStandZone` boxes. EQS spot queries filter them out, so Rook never parks in a doorway or on the bridge.

**Day + night.** `BP_TimeOfDay` owns the clock.
- One game day = **720 real seconds** (12 min) → 2 game minutes per real second. The game starts at 07:30.
- Sun pitch follows the hour; nights (20:00–06:00) are dark: sky light dims, moonlight is weak and blue, village lamps switch on.
- HUD shows `Day N  hh:mm`. Every schedule reads `BP_TimeOfDay.GetHour()`; `OnHourChanged(Hour)` fires once per game hour (restock at 06, lamps, barks).

---

## 2. Villagers + Smart Objects + subtitles

**Archetype: Villager** (`BP_Villager`, `AIC_Villager`, `BT_Villager`, `BB_Villager`) — 6 instances:

| Name | Colour | Job (work Smart Object) | Home |
|---|---|---|---|
| Tomas | Orange | Farmer — SO_Field | House 1 |
| Elsa | Green | Farmer — SO_Field | House 2 |
| Bram | Dark red | Smith — SO_Anvil | House 3 |
| Lina | Purple | Water carrier — SO_Well | House 4 |
| Oskar | Brown | Smith — SO_Anvil | House 5 |
| Wren | Teal | Farmer — SO_Field | House 6 |

(Mira — yellow — is the 7th villager, see §3.)

**Schedule (game hours):**

| Hours | Activity (BB `Activity`) | Behaviour |
|---|---|---|
| 06–12 | Work | Find a free work slot of the villager's job type, claim it, use it (montage), release it |
| 12–14 | Market | Find a free SO_Bench slot tagged `SO.Market` on the square, sit/idle, release |
| 14–19 | Work | As above |
| 19–23 | Inn | Find a free SO_Bench slot tagged `SO.Inn` inside the inn |
| 23–06 | Home | Walk inside their own house; the door closes behind them |

**Smart Objects (3 types, Gameplay Behavior based):** `SOD_Field` (2 slots per field, crouched work montage), `SOD_Anvil` (1 slot, hammering montage), `SOD_Well` (1 slot), `SOD_Bench` (2–4 slots, idle montage; tagged `SO.Market` or `SO.Inn` by its actor). Villagers use `BTTask_FindAndUseGameplayBehaviorSmartObject`: find → **claim** → move → use → **release**. A claimed slot is not visible to anyone else, so two villagers never share one.

**States and senses (Villager):**

| State | Enter when | Exit when |
|---|---|---|
| Schedule (Work/Market/Inn/Home) | default, chosen by `BTS_VillagerSchedule` every 1 s from the clock | flee or new hour band |
| Flee home | hears a `Combat` noise within **25 m** | at home and **30 s** without a new combat noise |

- Sense: AIPerception **hearing** 25 m (combat noises are reported by every attack, tag `Combat`).
- `BTS_VillagerSocial` (0.25 s): player within **4 m** → the villager looks at the player (focus); within **6 m** → greet bark, **30 s cooldown per villager**.

**Subtitle system** (`WBP_HUD` + `WBP_SubtitleLine`, fed by `BPC_Barker` on every speaker):
1. Bottom centre. Speaker name in the speaker's colour, then the line. **Max 2 lines** on screen.
2. Each line stays **3.5 s**. Extra lines wait in a **queue**; they never overlap.
3. Only speakers within **15 m** of the player are shown; opacity fades from 1.0 at ≤ 5 m to 0.35 at 15 m.
4. **DT_Barks**: ≥ 40 rows, columns `Speaker`, `Event` (gameplay tag `Bark.*`), `Text`. A bark picks a random row for (speaker, event). Per-event cooldowns live in `BPC_Barker`.

---

## 3. Shop — "Mira's Goods"

**Archetype: Vendor** (`BP_Mira` + `BP_Shop`).

| Rule | Number |
|---|---|
| Opening hours | **06:00–20:00** (all day, closed at night; changed from 08:00 on the user's request). Mira leaves home `ShopCommuteLead` (1 game hour) early so she is at the stall when it opens; if the game starts in her working time she starts at the stall. Sign: OPEN (Mira there), BACK SOON (open hours but Mira away), CLOSED. Outside the hours Mira says a "closed" line when the player comes within 5 m |
| Hours board | "MIRA'S WORKING HOURS" board beside the stall: the hours from DA_AITuning, the game clock and the state, refreshed every second |
| Interact | Press **E** within 3 m of Mira while open → `WBP_Shop` |
| Items | **8 rows in DT_Items** (Name, Icon, BuyPrice, StartStock) + 1 locked row (Warden's Ember) unlocked when the Warden dies |
| Buy / sell | Sell price = **50 %** of buy price. Gold shown on the HUD. Start gold 120 |
| Stock | Goes down when the player buys, back to `StartStock` at **06:00** |
| Lines | Mira barks on Buy, Sell, NotEnoughGold, Closed, Greet |

---

## 4. Companion — "Rook"

**Archetype: Companion** (`BP_Rook`, `AIC_Rook`, `BT_Rook`, `BB_Rook`).

| Behaviour | Rule / number |
|---|---|
| Follow spot | `EQS_FollowSpot` re-run every **0.5 s** (BTService_RunEQS): donut 2.5–5 m around the player, behind the player's shoulder line (dot test), visible from the player (trace), on the NavMesh (pathfinding test), **not in front of the camera** (dot test camera→player vs camera→item < 0.9), not in a NoStand zone (distance ≥ 3 m). |
| Hysteresis | Rook keeps his current spot while it is still valid (2.2–5.5 m from the player and not in front of them); only then does he take the newest EQS winner. No jitter. |
| Sprint | > **12 m** from the player → sprint speed 750 (walk 450) |
| Teleport | > **40 m** and not rendered for 0.5 s → teleport to a NavMesh point **7 m behind the camera** (out of view), then walk in |
| Commands | **1** Follow · **2** Stay · **3** Attack my target. Current command shown on the HUD |
| Assist | Attacks what the player attacks (player's `CurrentTarget`), keeps **3–6 m** from the enemy (`EQS_RookCombatSpot`) and stays **out of the player's line of fire** (dot test). Bolt damage 8, every 1.5 s |
| Never steals the boss kill | The Warden ignores lethal damage that does not come from the player |
| Heal | Once every **60 s** when the player's HP < **30 %**, +40 HP |
| Step aside | Player within **1.5 m** and moving → Rook moves 2.5 m to the side |
| Barks (≥ 8 events) | EnterVillage, PlayerLowHP, Kill, SeeBoss, SeeBandits, Heal, CmdFollow, CmdStay, CmdAttack, Night, Morning, CatchUp — global bark cooldown 6 s |

States: **Follow → Stay → Attack** (command), plus **StepAside** (interrupt) and **Teleport** (service side effect).

---

## 5. Bandits

**Archetype: Enemy** (`BP_Bandit`, `BP_BanditArcher`, `AIC_Bandit`, `BT_Bandit`, `BB_Bandit`).
Camp: 5 bandits (4 melee + 1 archer). Forest road: 2 road patrols. Total 7.

**State chain:** `PATROL → SUSPICIOUS → INVESTIGATE → COMBAT → SEARCH → RETURN` (+ RETREAT), stored in BB `AlertState` (enum `E_AlertState`) and mirrored as gameplay tag `AI.State.<Name>` on the pawn.

| Sense / state | Numbers |
|---|---|
| Sight | radius **1500 cm** · lose sight **2000 cm** · half-angle **70°** · max age 5 s |
| Hearing | range **2000 cm** |
| Damage | always → Combat against the instigator |
| Suspicious | **2 s**: stop, turn to the stimulus, bark ("Did you hear that?") |
| Investigate | walk to the **last known position** (never to the real one) |
| Combat | see below |
| Search | **20 s** of EQS search points (8 m around the last known position), then Return |
| Return | walk back to the home/patrol start, then Patrol |
| Retreat | HP ≤ **20 %** and no ally within **10 m** → flee (EQS_Flee, 10–20 m away from the player) |

**Combat rules:**
1. **Attack tokens:** max **2** melee bandits attack at the same time (`BP_HollowGameMode.TryAcquireToken/ReleaseToken`, checked by the custom decorator `BTD_HasAttackToken`). The others circle 4–7 m around the player (`EQS_Circle`) and wait.
2. **Archer:** `EQS_ArcherSpot` — donut **10–15 m** from the player with line of sight (trace) and a path. Fires every 2 s; **the first arrow misses on purpose**.
3. **Cover:** after being hit (no token), `EQS_Cover` — a point within 10 m **hidden from the player** (trace blocked), closest to the bandit. Holds cover 3 s.
4. **Alert others:** when a bandit commits to Combat it reports a **noise** (tag `Alert`, 20 m). Allies who hear it Investigate.
5. Melee damage 10 (cooldown 1.2 s), arrow damage 8, bandit HP 60, archer HP 40.

**Custom Blueprint BT nodes:** `BTT_SetAlertState`, `BTT_PickPatrolPoint`, `BTT_MeleeAttack`, `BTT_ShootArrow`, `BTT_Bark`, `BTT_ResolveSuspicion`, `BTS_BanditSenses`, `BTD_HasAttackToken`.

---

## 6. Boss — "The Warden"

**Archetype: Boss** (`BP_Warden`, `AIC_Warden` with **StateTreeAIComponent**, `ST_Warden`, global task `STT_WardenBrain`).

- In the ruins arena. The **gate closes** when the player enters (`BP_BossArena`), the **boss HP bar** appears at the top of the HUD.
- **Enemy health bars (all enemies, Team 1):** a small red bar (`WBP_EnemyHP`, screen-space widget component on `BP_HMCharacter`) over the enemy while it sees the player (the player is among its AI perception's currently perceived actors by sight, checked every 0.25 s) and for `EnemyHPBarTime` (4 s) after it is hit or last saw the player.
- **Name tags (every NPC, not the player):** the character's `DisplayName` over its head (`WBP_NameTag`, screen-space widget component `NameWidget`), red for enemies (above their health bar), blue for Rook, warm white for villagers and Mira; shown within `NameTagRange` (25 m), hidden when dead.
- HP 600. **Phases:** 1 = 100–60 %, 2 = 60–30 %, 3 = 30–0 %.
- **Readable state on the boss bar:** two black lines on the bar at 60 % and 30 % (`BossPhase2Pct`, `BossPhase3Pct`) show where the Warden turns angrier; the line under the bar says the phase and what he is doing (`PHASE 2 - CHARGE`, `STUNNED - hit it now!`, `- ENRAGED`, `PHASE 3 - PHASE SHIFT!`), from `BP_Warden.BossStatus`.
- **Phase shift** (state `Fight/PhaseShift`, act 6, tag `AI.Boss.PhaseShift`): crossing a phase line interrupts any act at once. The Warden screams (`SW_WardenScream`, the phase 2 line "You test my patience."), at `BossShiftSmashAt` (1.1 s) smashes the ground (`SW_WardenSmash`, an 8 m shock ring), the player's screen blurs for `BossShiftBlurTime` (2.5 s) and phase 3 enrages; at `BossShiftTime` (3.4 s) the fight goes on in the new phase. He takes no damage during the shift, so a big hit cannot skip a phase's warning.

| Attack | What happens | When | Cooldown |
|---|---|---|---|
| Slam | **0.8 s telegraph** (red circle grows on the ground), then a **4 m** area hit, 25 dmg | all phases | 4 s |
| Charge | 0.6 s telegraph, runs at the player (1400 cm/s, max 2 s). **Hits a wall → stunned 2 s and vulnerable (×2 damage)**. Hits the player → 20 dmg | all phases | 7 s |
| Throw | Lobbed boulder when the player is **≥ 8 m** away, 15 dmg | phase 2+ | 5 s |
| Summon | **2 bandits** join the fight (once) | phase 3 | once |

- **Choice:** `ST_Warden` state "Fight" uses **TrySelectChildrenWithHighestUtility**. Each attack state has considerations bound to `STT_WardenBrain` outputs:
  - Slam: distance curve (1.0 at ≤ 4 m → 0 at 8 m) × SlamReady.
  - Charge: distance curve (peak 6–14 m) × ChargeReady.
  - Throw: distance curve (0 below 8 m → 1.0 at 15 m) × ThrowReady; enter condition Phase ≥ 2.
  - Summon: constant 1.0 × SummonReady; enter condition Phase = 3.
  - Approach (fallback): constant 0.15.
  Not random — change a curve and the boss gets a new personality.
- **Enrage** at 30 % HP: **+25 % speed**, red tint, bark.
- **Death:** gate opens, the player gets **250 gold**, Mira starts selling **Warden's Ember**.

---

## 7. Tech map (minimums → assets)

| Requirement | Asset(s) |
|---|---|
| 1 Behavior Tree with ≥ 3 custom BTT/BTS/BTD Blueprint nodes | `BT_Bandit` + 8 custom nodes (§5) |
| 1 StateTree with utility considerations | `ST_Warden` |
| ≥ 3 EQS queries | `EQS_Cover`, `EQS_ArcherSpot`, `EQS_FollowSpot` (+ `EQS_Circle`, `EQS_SearchPoint`, `EQS_Flee`, `EQS_RookCombatSpot`) |
| AIPerception sight + hearing on the AIControllers | `AIC_Bandit` (sight + hearing + damage), `AIC_Rook` (sight), `AIC_Villager` (hearing), `AIC_Warden` (sight) |
| ≥ 2 Smart Object types in use | `SOD_Field`, `SOD_Anvil`, `SOD_Well`, `SOD_Bench` |
| Gameplay tags for AI states | `AI.State.Patrol/Suspicious/Investigate/Combat/Search/Return/Retreat`, `AI.Villager.*`, `AI.Rook.*`, `AI.Boss.Phase1-3`, `Bark.*`, `SO.*` |
| All numbers in DA_AITuning; barks and items in DataTables | `DA_AITuning`, `DT_Barks`, `DT_Items` |

## 8. Tuning table (DA_AITuning defaults)

| Group | Field | Value |
|---|---|---|
| Time | DayLengthSeconds | 720 |
| Time | StartHour | 7.5 |
| Villager | WalkSpeed / RunSpeed | 160 / 450 |
| Villager | LookAtRange / GreetRange / GreetCooldown | 400 / 600 / 30 |
| Villager | CombatHearingRange / QuietTimeToReturn | 2500 / 30 |
| Subtitles | LineDuration / MaxLines / Range / FullOpacityRange / MinOpacity | 3.5 / 2 / 1500 / 500 / 0.35 |
| Shop | OpenHour / CloseHour / RestockHour / SellFactor / StartGold / InteractRange / ClosedBarkRange | 8 / 20 / 6 / 0.5 / 120 / 300 / 500 |
| Rook | FollowMin / FollowMax / FollowRequery | 250 / 500 / 0.5 |
| Rook | SprintDistance / TeleportDistance / TeleportBehindCamera | 1200 / 4000 / 700 |
| Rook | WalkSpeed / SprintSpeed | 450 / 750 |
| Rook | AssistMin / AssistMax / AttackDamage / AttackCooldown | 300 / 600 / 8 / 1.5 |
| Rook | HealThreshold / HealCooldown / HealAmount | 0.3 / 60 / 40 |
| Rook | StepAsideTrigger / StepAsideDistance / BarkCooldown | 150 / 250 / 6 |
| Bandit | SightRadius / LoseSightRadius / HalfAngle / HearingRange / MaxAge | 1500 / 2000 / 70 / 2000 / 5 |
| Bandit | SuspiciousTime / SearchTime / SearchRadius | 2 / 20 / 800 |
| Bandit | MaxMeleeTokens / MeleeRange / MeleeDamage / MeleeCooldown | 2 / 180 / 10 / 1.2 |
| Bandit | CircleMin / CircleMax / CoverRadius / CoverHoldTime | 400 / 700 / 1000 / 3 |
| Bandit | ArcherMin / ArcherMax / ArrowDamage / ArcherFireInterval / ArrowSpeed | 1000 / 1500 / 8 / 2 / 2500 |
| Bandit | AlertNoiseRange / RetreatHealthPct / RetreatAllyRadius | 2000 / 0.2 / 1000 |
| Bandit | HP / ArcherHP / PatrolSpeed / CombatSpeed | 60 / 40 / 200 / 450 |
| Boss | HP / Phase2Pct / Phase3Pct | 600 / 0.6 / 0.3 |
| Boss | SlamRadius / SlamTelegraph / SlamDamage / SlamCooldown | 400 / 0.8 / 25 / 4 |
| Boss | ChargeSpeed / ChargeTelegraph / ChargeMaxTime / ChargeDamage / StunTime / VulnerableMultiplier / ChargeCooldown | 1400 / 0.6 / 2 / 20 / 2 / 2 / 7 |
| Boss | ThrowMinRange / ThrowDamage / ThrowCooldown | 800 / 15 / 5 |
| Boss | SummonCount / EnrageSpeedMultiplier / WalkSpeed / RewardGold | 2 / 1.25 / 300 / 250 |
| Player | HP / MeleeDamage / MeleeRange / BoltDamage / BoltCooldown / CombatNoiseRange | 100 / 20 / 200 / 15 / 0.6 / 2500 |
| Player | OffRoadFactor | 0.5 |
| Enemies | EnemyHPBarTime (s a health bar stays after a hit or after the enemy last saw the player) | 4 |
| Villagers / Mira / Rook | NavOffRoadCost / NavRoadCost (NQF_PreferRoad) | 8 / 1 |
| All NPCs | NameTagRange (cm) | 2500 |

## 9. Build order (one layer at a time, test after each)

1. This file → commit.
2. Data layer: gameplay tags, enums/structs, PDA_AITuning + DA_AITuning, DT_Barks, DT_Items.
3. World blockout: landscape, river, bridge, roads (NavArea_Road), village, farm, camp, forest road + Old Wall Nav Link, ruins arena; invokers; time of day.
4. Characters + player + HUD + subtitles.
5. Bandits (BB → BT → custom nodes → EQS → controller + perception) → PIE test with the Gameplay Debugger.
6. Villagers + Smart Objects + schedule.
7. Shop + Mira.
8. Rook.
9. The Warden (StateTree utility).
10. Debugger screenshots, Visual Logger capture, video — see CHECKLIST.md.

---

## 10. As built (2026-12-05)

What changed while building, and why. Every change has a debug.md entry or a reason here.

### 10.1 Changes per system

| System | Design said | Built | Why |
|---|---|---|---|
| Navigation | Invokers on every AI pawn | Plus static `BP_NavAnchor` invokers along the village → farm road and at both ends | Long villager routes had no navmesh at the far end (debug.md 16) |
| Villagers | Inn 19–23, home 23–06 | Inn 18–20, **home from 20:00 (nightfall) to 06:00**, each villager in their own house (7 houses for 7 villagers incl. Mira). If a villager is ever added without a house, placement gives them a shared one, two per house, in turn | At night everyone sat in the one inn for three hours, which looked like the whole village sleeping in one house (user request) |
| Villagers | Stand at home | **Asleep at night:** at home (within `VillagerSleepRadius` 2 m of the home spot) a villager lies on the floor (mesh rolled onto its back), does not look at the player and never greets. A player jumping within `VillagerWakeRange` (4.5 m) wakes them: they stand, face the player and complain (`Bark.Villager.WokenUp`, 4 lines, e.g. "Hey man, it is the middle of the night, go sleep."; one every `VillagerWokenBarkCooldown` 4 s), then lie down again `VillagerWakeTime` (12 s) after the last jump. `BTS_VillagerSocial.Night` + `BP_Villager.NightRest/SetAsleep` |
| Villagers | Walk everywhere | **AI LOD catch-up**: an unseen villager far from its destination and from the player is moved near the destination; seen villagers always walk | A true-scale walk took six game hours on a 12-minute day (debug.md 15) |
| Smart Objects | 4 definitions, benches tagged `SO.Market` / `SO.Inn` | 5 definitions: `SOD_Field`, `SOD_Anvil`, `SOD_Well`, `SOD_MarketBench`, `SOD_InnBench`, all using our behavior `BP_GB_UseSlot` (config `BP_GBC_UseSlot`: looping montage, face the object) | The engine's animation behavior did not play the montage here (debug.md 13); every branch first stops the old behavior (debug.md 14) |
| Bandits | 8 custom BT nodes | 9: `BTS_FocusTarget` added | Moving archers lost their target focus (debug.md 7) |
| Bandits | Sight: radius, lose radius, 70° half-angle | Plus close-range awareness: `AutoSuccessRangeFromLastSeenLocation` 400 cm, cone apex moved 120 cm back (`PointOfViewBackwardOffset`), near clip 80 cm | Bandits crowding the player lost sight at 1–2 m (player beside them, other bandits' meshes blocking the trace) and walked off to search (debug.md 25, found with the Visual Logger) |
| Bandits | — | **Hiding bushes** (`BP_HideBush`, 7 placed: camp entrance, one inside the camp, forest road). An invisible box blocks only the Visibility channel that AI sight traces, so a bandit outside cannot see a player inside, even at 2–3 m; pawns walk through it and it does not change the navmesh. A bandit that walks into the bush sees you, and one that watched you go in keeps seeing you within `BanditAutoSeeRange`. The HUD says "Hidden in the bush" | Stealth needs a counter-play to sight: the player can avoid a fight or set up an ambush, and the rule "they must not see you go in" keeps it fair (user request) |
| Bandits | Hiding: a bush blocks sight | **Bush rules:** (1) a bandit already in Combat keeps the player who hides in a bush (it knows which bush); (2) a bandit that is only Suspicious loses the player in the bush and investigates the spot where it last saw them; (3) any bandit within `BanditBushDetectRange` (3 m) of the player's bush finds them and attacks | Hiding should beat a guess, not a fight (user request) |
| Bandits | Combat alerts others with a noise (they investigate) | A bandit that starts a fight also calls every bandit within `AlertNoiseRange` (20 m) **into the fight** (`AlertAllies` → `JoinFight`: same target, run to it). Called bandits do not call further, so the alarm does not spread across the map | The squad should fight together, not trickle in one by one (user request) |
| Bandits | — | EQS points are projected onto the navmesh before the path test | Unprojected points on slopes all failed (archer near the tower) |
| Rook | EQS_FollowSpot scored "closest to Rook" | Also scores "beside the player" and "close to the player"; a fallback point when every EQS item fails (indoors) | Rook stood behind the camera, or 25 m away when the player was inside a house (debug.md 19, 20) |
| Rook | Never steals the boss kill | Built in `BP_Warden.OnModifyDamage`: a hit that is not the player's leaves the Warden at 1 HP | Found missing in the docs review (debug.md 23) |
| Rook | — | Spawns 2.5 m to the player's right, in view | Placed 3 m behind, he filled the edge of the screen at the start |
| Warden | Considerations bound to `STT_WardenBrain` outputs | The brain (global task) writes `DistM`, `SlamReady`, `ChargeReady`, `ThrowReady`, `SummonReady` onto `BP_Warden` every tick; the considerations bind to those Actor properties | The StateTree tool binds consideration inputs only to the context actor or root parameters |
| Warden | States = attacks | `Root → Dormant` (guard act; enter: `bAwake` false) and `Fight` (enter: `bAwake` true; leaves when `bAwake` turns false). One state task `STT_WardenAct` (parameter `Act` 0–5) runs every act and finishes when the act ends | One task class for all acts; the Warden waits until the player enters the arena |
| Warden | Phase change = a bark (phase 2) or enrage (phase 3) at once | A `PhaseShift` child of `Fight`: every act state has an OnTick transition to it while `bPhaseShift` is set, and enter condition `bPhaseShift` false; scream, ground smash, screen blur, no damage taken, then back to the utility choice | The user asked for a visible phase change: the player gets a clear "the fight just changed" moment |
| HUD | Boss HP bar | Plus black phase lines at 60 % / 30 % and a state line under the bar; a full-screen `BackgroundBlur` under the HUD for the phase-shift smash | The user asked to see the Warden's states and where he gets angrier |
| Warden | — | While dormant the brain writes neutral inputs (`DistM` 99, ready flags 0); the dormant Warden takes no damage and turns to watch the player approach | Stale inputs from the last fight (debug.md 21); no cheese from outside the arena |
| Warden | Summon 2 bandits | 1 melee bandit + 1 archer (`SummonCount` 2) at two summon spots; they fight the player and stay after the Warden dies; a reset removes them | A mixed pair forces the player to move |
| Arena | Gate closes, opens on death | `BP_BossArena` checks every 0.2 s: the fight starts within 26 m (height difference < 8 m); it **resets** when the player dies or goes beyond 32 m (full HP, phase 1, dormant, gate open); the death opens the gate and pays the reward | A fair retry instead of a half-dead boss |
| Data | Numbers in DA_AITuning | 129 fields (ShopCommuteLead, PlayerOffRoadFactor, EnemyHPBarTime, NavOffRoadCost, NavRoadCost, NameTagRange, the 3 bandit close-range sight fields and the 4 Warden phase-shift fields added later). 8 were added at the end (Rook/Boss sight radii and angles, bandit flee distances) so that **every** asset-held number is in DA_AITuning and `sync_tuning.py` can check it | The last literals in the build scripts |
| World | Lamps light the village at night | The lamp head and light now sit on the 3 m post | The scaled post was the Blueprint's root and lifted them to 9 m (debug.md tooling table) |

**Known limits (kept on purpose):**
- Act timings that match an animation (summon spawn at 0.6 s, slam recovery 0.8 s, throw release 0.6 s) stay in `BP_Warden` next to the montage they belong to. Everything a designer tunes is in DA_AITuning.
- The Rook follow re-query interval (`RookFollowRequery`) is stored in `BT_Rook` when the tree is built. After changing it, rebuild the tree (`12_rook.py` step `bt`); `sync_tuning.py` covers perception and EQS only.
- The utility curves (distance bands of each attack) live in `ST_Warden`, not in DA_AITuning: they are the boss's personality and are edited in the StateTree editor.

### 10.2 Tech map as built

| Requirement | As built |
|---|---|
| Behavior Tree with ≥ 3 custom Blueprint nodes | `BT_Bandit` with **9**: `BTT_SetAlertState`, `BTT_PickPatrolPoint`, `BTT_MeleeAttack`, `BTT_ShootArrow`, `BTT_Bark`, `BTT_ResolveSuspicion`, `BTS_BanditSenses`, `BTS_FocusTarget`, `BTD_HasAttackToken`. Also `BT_Villager` (`BTS_VillagerSchedule`, `BTS_VillagerSocial`) and `BT_Rook` (`BTS_RookBrain`) |
| StateTree with utility considerations | `ST_Warden`: state `Fight` uses *Try Select Children With Highest Utility*. Slam, Charge and Throw each have two Float Input considerations, a distance curve and a readiness input (0 or 1), combined with the default *And* (minimum): a ready attack scores its curve value, an attack on cooldown scores 0. Summon: constant 1.0 and readiness. Approach: constant 0.15 as the fallback. Phase gates are enter conditions. Global task `STT_WardenBrain`, state task `STT_WardenAct` |
| ≥ 3 EQS queries | **7**: `EQS_Cover`, `EQS_ArcherSpot`, `EQS_Circle`, `EQS_SearchPoint`, `EQS_Flee`, `EQS_FollowSpot`, `EQS_RookCombatSpot`; contexts `EQC_Target`, `EQC_LastKnown`, `EQC_Player`, `EQC_Camera`, `EQC_NoStand` |
| AIPerception | `AIC_Bandit` sight + hearing + damage, `AIC_Villager` hearing, `AIC_Rook` sight, `AIC_Warden` sight |
| ≥ 2 Smart Object types | 5 definitions (above); the six villagers claim, use and release them through the 12-minute day |
| Gameplay tags | 69: `AI.State.*` 7, `AI.Villager.*` 5, `AI.Rook.*` 5, `AI.Boss.*` 5 (Phase1–3, Stunned, Enraged), `Bark.*` 40, `Noise.*` 2, `SO.*` 5 |
| Data | `DA_AITuning` (129 fields), `DT_Barks` (54 lines, 5 speakers), `DT_Items` (8 items + the locked Warden's Ember); `sync_tuning.py` keeps perception and EQS in step with DA_AITuning |

### 10.3 DA_AITuning values as built

Distances in cm, times in seconds (hours where the name says Hour), percentages as 0–1. Generated from `Tools/AgentScripts/hm_data.py`, the file `01_data.py` fills DA_AITuning from.

| Group | Field and value |
|---|---|
| Time | DayLengthSeconds 720 · StartHour 7.5 · NightStartHour 20 · NightEndHour 6 |
| Villager | VillagerWalkSpeed 160 · VillagerRunSpeed 450 · LookAtRange 400 · GreetRange 600 · GreetCooldown 30 · CombatHearingRange 2500 · QuietTimeToReturn 30 · WorkStartHour 6 · MarketStartHour 12 · MarketEndHour 14 · InnStartHour 18 · HomeStartHour 20 · SlotUseTime 40 · SmartObjectSearchRadius 4000 · CatchUpDistance 6000 · CatchUpPlayerDistance 4000 |
| Subtitles | SubLineDuration 3.5 · SubMaxLines 2 · SubRange 1500 · SubFullOpacityRange 500 · SubMinOpacity 0.35 |
| Shop | ShopOpenHour 6 · ShopCommuteLead 1 · ShopCloseHour 20 · ShopRestockHour 6 · ShopSellFactor 0.5 · StartGold 120 · ShopInteractRange 300 · ShopClosedBarkRange 500 |
| Rook | RookFollowMin 250 · RookFollowMax 500 · RookFollowRequery 0.5 · RookSprintDistance 1200 · RookTeleportDistance 4000 · RookTeleportBehindCamera 700 · RookWalkSpeed 450 · RookSprintSpeed 750 · RookAssistMin 300 · RookAssistMax 600 · RookAttackDamage 8 · RookAttackCooldown 1.5 · RookHealThreshold 0.3 · RookHealCooldown 60 · RookHealAmount 40 · RookStepAsideTrigger 150 · RookStepAsideDistance 250 · RookBarkCooldown 6 · RookSightRadius 2500 · RookLoseSightRadius 3000 · RookHalfAngle 75 |
| Bandit | BanditSightRadius 1500 · BanditLoseSightRadius 2000 · BanditHalfAngle 70 · BanditHearingRange 2000 · BanditMaxAge 5 · BanditAutoSeeRange 400 · BanditSightBackOffset 120 · BanditSightNearClip 80 · BanditBushDetectRange 300 · BanditSuspiciousTime 2 · BanditSearchTime 20 · BanditSearchRadius 800 · BanditMaxMeleeTokens 2 · BanditMeleeRange 180 · BanditMeleeDamage 10 · BanditMeleeCooldown 1.2 · BanditCircleMin 400 · BanditCircleMax 700 · BanditCoverRadius 1000 · BanditCoverHoldTime 3 · ArcherMin 1000 · ArcherMax 1500 · ArrowDamage 8 · ArcherFireInterval 2 · ArrowSpeed 2500 · AlertNoiseRange 2000 · RetreatHealthPct 0.2 · RetreatAllyRadius 1000 · BanditHP 60 · ArcherHP 40 · BanditPatrolSpeed 200 · BanditCombatSpeed 450 · BanditFleeMin 1000 · BanditFleeMax 2000 |
| Boss | BossHP 600 · BossPhase2Pct 0.6 · BossPhase3Pct 0.3 · SlamRadius 400 · SlamTelegraph 0.8 · SlamDamage 25 · SlamCooldown 4 · ChargeSpeed 1400 · ChargeTelegraph 0.6 · ChargeMaxTime 2 · ChargeDamage 20 · StunTime 2 · VulnerableMultiplier 2 · ChargeCooldown 7 · ThrowMinRange 800 · ThrowDamage 15 · ThrowCooldown 5 · SummonCount 2 · EnrageSpeedMultiplier 1.25 · BossWalkSpeed 300 · BossRewardGold 250 · BossShiftTime 3.4 · BossShiftSmashAt 1.1 · BossShiftBlurTime 2.5 · BossShiftBlurStrength 10 · BossSightRadius 3500 · BossLoseSightRadius 4000 · BossHalfAngle 70 |
| Player | PlayerHP 100 · PlayerWalkSpeed 500 · PlayerSprintSpeed 2250 (3x the first 750, on the user's request) · PlayerMeleeDamage 20 · PlayerMeleeRange 200 · PlayerMeleeCooldown 0.5 · PlayerBoltDamage 15 · PlayerBoltCooldown 0.6 · CombatNoiseRange 2500 · PlayerOffRoadFactor 0.5 |
