# Hollowmere — progress log

DGD727 · Week 10 · Lab Task 07 · Unreal Engine 5.8, Blueprints only.
Built with an AI agent (Claude Code) driving the editor through MCP (the editor's own MCP server plus VibeUE), one
layer at a time, from `ai_design.md`. Every build step is a re-runnable Python script in `Tools/AgentScripts/`
(`01_data.py` … `13_warden.py`); the PIE probes used for testing are in `Tools/AgentScripts/tests/`.

> **Student:** <!-- FILL: Name Surname -->
> **My part, in my own words:** <!-- FILL: what you decided, changed, tested and recorded yourself (design intent, tuning changes, screenshots, video). 3–6 sentences. -->

---

## Status — 2026-12-05

| Area | State |
|---|---|
| World, navigation, 12-minute day/night | Done |
| 6 villagers + Mira: schedules, 5 Smart Object types, subtitles | Done |
| Mira's Goods (shop) | Done |
| Rook (companion) | Done |
| Bandit squad (7: camp 4 melee + 1 archer, road 2) | Done |
| The Warden (StateTree with utility) | Done |
| Docs: `ai_design.md` (+ §10 as built), `debug.md` (27 AI bugs + tooling table), this file, `.claude/skills/game-ai/SKILL.md`, `CHECKLIST.md` | Done (FILL places left for the student) |
| Editor restart compile check | 0 `[Compiler]` lines, Map check 0 errors (after the fix in debug.md 17) |
| `sync_tuning.py check` | 28 perception / EQS values, 0 mismatches |
| Gameplay Debugger screenshots: perception cone, EQS points with scores, BT running | Done — `Docs/Screenshots/01`, `01b`, `03`, `04` |
| Visual Logger capture of a fight | Done — `Docs/Screenshots/10_visual_logger_fight.png` (the `.bvlog` file is optional, saved by hand) |
| Asset screenshots (BT graph, StateTree), git log screenshot, video, upload, FILL places | **Student** — see `CHECKLIST.md` |

## How to play and test

Open `Hollowmere.uproject` (UE 5.8). The map `L_Hollowmere` opens; press **Play**.

| Key | Action |
|---|---|
| W A S D, mouse | move, look |
| Shift / Space | sprint / jump |
| Left mouse / Right mouse | strike / throw a bolt (`AM_Throw`, upper body only, so you can throw while running) |
| E | talk to Mira, open and close the shop |
| 1 / 2 / 3 | Rook: Follow / Stay / Attack my target |
| T | skip one game hour |
| Shop: Up, Down / Enter / Backspace | select / buy / sell |

Where things are (metres, X = east, Y = south, as in `ai_design.md` §1): you start in the village at (-226, 126).
Farm (0, 250). Bridge (-120, -80), the only river crossing. Forest road with the Old Wall drop north of the river.
Bandit camp (260, 80). Ruins arena with the Warden (300, -320) on the hill. The day starts at 07:30 and lasts 12 minutes.

## Build log

| # | Commit | When | Layer | Tested with |
|---|---|---|---|---|
| 1 | `b082074` | 12-04 17:22 | Design first: `ai_design.md`, before any asset | — |
| 2 | `6002548` | 12-04 17:32 | Data: gameplay tags, enums, structs, `DA_AITuning`, `DT_Barks`, `DT_Items` | field read-back (0 mismatches) |
| 3 | `2c737a8` | 12-04 17:59 | World: landscape, roads (`NavArea_Road`), river + bridge, village, farm, camp, Old Wall nav link, ruins arena, foliage, `BP_TimeOfDay` | screenshots, navmesh around invokers |
| 4 | `ccae94f` | 12-04 18:51 | Player, HUD, subtitles, barker, projectile, game mode with attack tokens | PIE screenshots |
| 5 | `98d9cd1` | 12-04 22:54 | Bandit squad: `BT_Bandit` + 9 custom nodes, 5 EQS queries, perception, tokens | Gameplay Debugger + probes (debug.md 1–10) |
| 6 | `e4d2f01` | 12-05 08:22 | Villagers: schedules, Smart Objects, flee, greet, AI LOD catch-up | `vill.py` (debug.md 11–16) |
| 7 | `4baed4f` | 12-05 08:46 | Mira's Goods: open/closed, buy/sell, stock, restock, Ember lock | `shoptest.py`: closed at 07:30, open after 08:00 (hours later changed to 06:00-20:00, see debug.md), buy, sell, not enough gold, sold out, restock, Ember after unlock |
| 8 | `5c10242` | 12-05 09:05 | Rook: follow spot, sprint, teleport, commands, assist, heal, step aside | `rooktest.py` (debug.md 18–20) |
| 9 | `fff10af` | 12-05 10:09 | The Warden: `ST_Warden` utility, `STT_WardenBrain`, `STT_WardenAct`, `BP_BossArena` | `wardentest.py`: dormant and invulnerable, wake at 20 m, gate, utility choices, slam and charge telegraphs, wall stun ×2, phase 2 throw, phase 3 enrage + summon, death bark, reward + Ember, reset on player death (debug.md 21–22) |
| 10 | `98ff0a9` | 12-05 13:46 | `sync_tuning.py`; stale-signature fix; only the player kills the Warden; lamp root fix; Rook spawn in view | sync check/apply in PIE, editor restart, Rook hits leave the Warden at 1 HP |
| 11 | `945231e` | 12-05 14:13 | Docs: this file, the game-ai skill, `ai_design.md` §10, `CHECKLIST.md`, PIE probes in the repo, `tests/tp.py` (teleport to the places to film), `Tools/package_submission.ps1` (builds the upload zips) | `tp.py` in PIE: all 8 places, screenshots; the packaging script on a test name: both zips open with the right files |

| 12 | `4768826` | 12-05 15:49 | Player could not move: input events bound to the project's actions | real key presses in PIE: W moves 7 m |
| 13 | `3e7571f` | 12-05 16:08 | Mira's Goods open 06:00–20:00, Mira at the stall on time, working-hours board (user request) | shop probe while skipping hours (debug.md 24) |
| 14 | `7fe4953` | 12-05 16:14 | Sprint 3x faster (user request) | speed read-back in PIE |
| 15 | `bfbada4` | 12-05 16:47 | Off-road slowdown, NPCs prefer roads (`NQF_PreferRoad`), enemy health bars, throw animation (user request) | road / off-road speed probe, path cost probe, screenshots |
| 16 | `c82a482` | 12-05 17:00 | "Slowed because of grass" note, Rook command messages (user request) | screenshots in PIE |
| 17 | `067d1da` | 12-05 17:07 | Name tags over every NPC | screenshots in PIE |
| 18 | `83a2d95` | 12-05 | Debugger proof: GDT screenshots, Visual Logger fight capture; bandits keep seeing a player beside them (debug.md 25) | camp fight sampled for 40 s: all bandits in Combat, target visible |
| 19 | (this commit) | 12-05 | The Warden's states on the boss bar (phase lines at 60 % / 30 %, state line), phase shift: scream, ground smash, screen blur, then the next phase (user request); placeholder sounds made by `make_sounds.py` | `wardentest.py` in PIE: hurt to 58 % and 28 % → PhaseShift, damage blocked during it, tag `AI.Boss.PhaseShift`, then Phase2 / Enraged; screenshots 12, 13 |

| 19 | (this commit) | 12-05 | Hiding bushes: `BP_HideBush` blocks bandit sight, 7 placed at the camp and the forest road, "Hidden in the bush" note (user request) | PIE: inside a camp bush, unseen for 18 s with bandits 10–14 m away and one at 2.4 m facing it; 5 m outside the same bush, seen within 3 s and attacked |
| 20 | (this commit) | 12-05 | Villagers go home at nightfall (20:00), each to their own house; inn moved to 18–20; a villager without a house shares one (user request) | PIE: 19:10 all at the inn, Mira at the stall; 21:30 all 7 inside 7 different houses |
| 21 | (this commit) | 12-05 | Bush rules (fighting bandits keep you, suspicious ones investigate the bush, 3 m = found) and the squad call into the fight (user request); debug.md 26–27 | PIE: suspicious bandit walks to the bush and attacks at 1.4 m; fighting bandit keeps attacking after the player hides 7 m away; one bandit's fight pulls in the two within 20 m |
| 22 | (this commit) | 12-05 | Villagers sleep on the floor at home at night, no greetings; a player jumping in the house wakes them with a complaint (user request) | PIE: at 22:30 all 7 asleep; 1.8 m from Wren for 30 s, no bark; one jump, Wren stands, faces the player, says "Who jumps around in a house at this hour?"; asleep again 12 s later; all standing at 06:50 |

## Requirement → where to see it

| Requirement | Where | How to show it |
|---|---|---|
| BT with ≥ 3 custom BP nodes | `BT_Bandit` (9 nodes) | Gameplay Debugger on a bandit: the running branch and blackboard |
| StateTree with utility considerations | `ST_Warden` → `Fight` | Open `ST_Warden`: the considerations on Slam/Charge/Throw/Summon/Approach. In PIE: the StateTree track of the Rewind Debugger (Tools → Debug → Rewind Debugger; in UE 5.8 the StateTree debugger lives there), or `wardentest.py info` |
| ≥ 3 EQS queries | 7 queries (`ai_design.md` §10.2) | Gameplay Debugger EQS category on the archer (`EQS_ArcherSpot`) or Rook (`EQS_FollowSpot`) |
| Perception | `AIC_Bandit`, `AIC_Villager`, `AIC_Rook`, `AIC_Warden` | Gameplay Debugger Perception category: sight cone and hearing range |
| ≥ 2 Smart Object types | 5 `SOD_*` definitions | villagers at the fields, anvils, well, market and inn benches |
| Gameplay tags | 69 tags (`AI.State.*`, `AI.Boss.*`, `Bark.*` …) | `wardentest.py info` prints `AI.Boss.*`; tags change with the bark subtitles |
| DA_AITuning + DataTables | `DA_AITuning` (129 fields), `DT_Barks`, `DT_Items` | change a value, run `sync_tuning.py check` / `apply` |

## How the work was done

- **Design first.** `ai_design.md` was the first commit. Changes made while building are in its §10 with the reason.
- **One layer at a time, tested before the next.** Each layer was built by its own script, run step by step inside the
  editor's 30-second Python limit, then tested in PIE with a probe and screenshots before it was committed.
- **Bugs written down when found.** `debug.md` has what was seen, how it was found, the cause, the fix and a check.
- **Numbers in data.** Blueprints read `DA_AITuning` at runtime; the few asset-held numbers (perception, EQS) are synced by `sync_tuning.py`.
