# Hollowmere: your checklist

DGD727 · Week 10 · Lab Task 07. **Upload on UZEM by Wednesday 9 December 2026, 23:59.** One minute late = 0 points.

The game, the docs and the helper scripts are done. This list is what only you can do: write your parts, prove the
features (screenshots, Visual Logger, video) and upload. The brief's rule: *"A feature counts only if it is visible in
your video or in a debugger screenshot"*. Anything only written in PROGRESS.md gets half points at most.

Rough time: fill-ins 30 min · optional screenshots 20 min · git log screenshot 5 min · video 1.5–2 h · packing and upload 30 min.

`<project folder>` below means the folder that holds `Hollowmere.uproject`.

---

## The 8 proofs (DGD727 Week 10 lab): what is done, what is yours

| # | Proof | State | File (in the project folder) |
|---|---|---|---|
| 1 | `ai_design.md` written first: archetypes, states, senses, numbers | **Done** (first commit `b082074`, before any asset). **You:** lines 5–6 | `ai_design.md` |
| 2 | game-ai skill: at least 8 rules, each with why and how to check | **Done** (12 rules). **You:** read it, merge your Week 8 skill if you have one | `.claude\skills\game-ai\SKILL.md` |
| 3 | `PROGRESS.md` and `debug.md` with at least 5 AI bugs (what, cause, fix) | **Done** (27 AI bugs). **You:** `PROGRESS.md` lines 8–9 | `PROGRESS.md`, `debug.md` |
| 4 | Gameplay Debugger: perception cone | **Done** | `Docs\Screenshots\01_gdt_perception_bandit.png`, `01b_gdt_perception_bandit_close.png` |
| 5 | Gameplay Debugger: EQS points with scores | **Done** (Rook's EQS_FollowSpot, every point with its score) | `Docs\Screenshots\03_gdt_eqs_rook_follow.png` |
| 6 | Gameplay Debugger: Behavior Tree running | **Done** (BT_Bandit active branch + blackboard) | `Docs\Screenshots\04_gdt_bt_bandit.png` |
| 7 | One Visual Logger capture of a fight | **Done** (camp fight, a bandit's BehaviorTree log at 45 s). Optional: save the `.bvlog` (section 3) | `Docs\Screenshots\10_visual_logger_fight.png` |
| 8 | Video, max 5 min: a full day in the village, the shop, Rook in a fight, the bandit squad, the Warden from start to death | **You** (section 4) | your video file |

Also done: `Docs\Screenshots\08_da_aituning.png` (the numbers in data), `12_warden_phase_lines.png` (boss bar with the phase lines and state line), `13_warden_phase_shift.png` (the phase-shift smash with the blurred screen).

### Files and items only you can write

- [ ] `ai_design.md` line 5 (Author) and line 6 (design intent), in your own words
- [ ] `PROGRESS.md` line 8 (Student) and line 9 (My part), in your own words
- [ ] `Docs\Screenshots\11_git_log.png`: the git log screenshot (section 5)
- [ ] The video, 5:00 or less (section 4)
- [ ] The "Your submission details" table at the end of this file
- [ ] Optional screenshots: `02_gdt_eqs_archer.png`, `05_gdt_navmesh_road.png`, `06_bt_bandit_asset.png`,
      `07_st_warden_utility.png`, `09_dt_barks.png` (section 2), and `Docs\VisualLogger\fight.bvlog` (section 3)
- [ ] The two zips, the Google Drive link and the UZEM upload (sections 6–8)

## 0. Before you start

- [ ] Open `Hollowmere.uproject` (UE 5.8) and press **Play** once. You should see the clock at the top left
      (`Day 1 07:30`), your gold, `Rook: FOLLOW`, and Rook next to you.
- [ ] Can't move after pressing Play? Click once inside the game view. To skip that click every time, turn on
      **Edit → Editor Preferences → Level Editor → Play → Game Gets Mouse Control** (already on for this PC).
      **Shift + F1** gives the mouse back to the editor; **Esc** stops Play.
- [ ] Before every screenshot and recording, close mail, chat, browser tabs and personal files. No private data in a
      screenshot (brief, page 6).
- [ ] Skim `PROGRESS.md` (keys, where things are) and `ai_design.md` §10 (what was built and what changed).

## 1. Fill in your parts, in your own words

Search the files for `FILL`. Replace each `<!-- FILL: ... -->` comment with your own text and delete the comment.
Don't paste text the agent wrote. The brief says *"Your design, your words."*

| File | Line | What to write |
|---|---|---|
| `ai_design.md` | 5 | **Author:** your name and surname |
| `ai_design.md` | 6 | **Design intent:** 3–6 sentences. What should the player feel in Hollowmere, and why these behaviours (a living village, a fair bandit squad, a companion you forget is AI, a readable boss)? |
| `PROGRESS.md` | 8 | **Student:** your name and surname |
| `PROGRESS.md` | 9 | **My part:** 3–6 sentences. What you decided, changed, tested and recorded yourself. |

- [ ] Read `debug.md` and `.claude/skills/game-ai/SKILL.md` once. Change anything you would say differently.
- [ ] If you have a game-ai skill from Week 8, merge the two. The lecture says that skill "grows today": keep your
      old rules and add these.
- [ ] Every bug you meet while recording: one entry in `debug.md` (what, cause, fix) and one rule in the skill.
- [ ] Recommended: tune one number yourself and write it under "My part" (what you changed and why). Change it in
      `DA_AITuning`, not in a graph. If it is a perception or EQS value (sight, hearing, EQS radii), stop Play and run
      `py "<project folder>/Tools/AgentScripts/sync_tuning.py" apply` in the Output Log `Cmd` box.

## 2. Debugger screenshots

**Gameplay Debugger.** In Play, press the apostrophe key `'`.
- No apostrophe key: open the console (the key under Esc) and type `EnableGDT`.
- It shows the AI that is nearest the middle of your screen, so look straight at the bandit or at Rook.
- The top line lists the categories with numbers. Turn them on and off with the numpad keys 0–9. Without a numpad,
  use the console: `gdt.EnableCategoryName Perception` (or `EQS`, `BehaviorTree`, `Navmesh`).
- Bigger text: `gdt.fontsize 14`. Slow motion for a short moment: `slomo 0.25`, back with `slomo 1`.
- Take the screenshot with **Win + Shift + S** and select only the game view. Save it in `Docs/Screenshots/` with the
  file name from the table.

**Teleport helper.** With Play running, type this in the Output Log `Cmd` box (use forward slashes in the path):
`py "<project folder>/Tools/AgentScripts/tests/tp.py" camp`. The places are `village`, `shop`, `farm`, `bridge`,
`wall`, `road`, `camp` and `gate` (`tp.py list` shows what each one is). Rook catches up by himself: more than 40 m
away and not seen, he teleports to a hidden spot near you.

| # | File name | What must be visible | How |
|---|---|---|---|
| 1 | `01_gdt_perception_bandit.png` | **Done.** A bandit's sight cone (15 m, 70°) and hearing range | `tp.py camp`, walk closer until a bandit turns to you, look at him, Perception category |
| 2 | `02_gdt_eqs_archer.png` | Optional (03 already proves EQS scores): EQS_ArcherSpot points, 10–15 m from you | fight at the camp, stay 15+ m from the archer so he repositions, look at him, EQS category |
| 3 | `03_gdt_eqs_rook_follow.png` | **Done.** EQS_FollowSpot points behind you, each with its score | walk in the open, look at Rook, EQS category (he runs it every 0.5 s) |
| 4 | `04_gdt_bt_bandit.png` | **Done.** BT_Bandit running: active branch and blackboard values | look at a bandit in combat or patrol, BehaviorTree category |
| 5 | `05_gdt_navmesh_road.png` | navmesh only around the AI (invokers), road tiles in their own brown-orange colour (cheaper NavArea_Road) | `tp.py wall`, Navmesh category |
| 6 | `06_bt_bandit_asset.png` | the 9 custom nodes (BTT_, BTS_, BTD_) in the tree | open `Content/Hollowmere/AI/Bandit/BT_Bandit` (Play stopped) |
| 7 | `07_st_warden_utility.png` | the Fight state's children with utility considerations | open `Content/Hollowmere/AI/Warden/ST_Warden`, select Slam or Throw |
| 8 | `08_da_aituning.png` | **Done.** The numbers in data | open `Content/Hollowmere/Data/DA_AITuning` |
| 9 | `09_dt_barks.png` | 40+ lines with their event tags | open `Content/Hollowmere/Data/DT_Barks` |
| 10 | `10_visual_logger_fight.png` | **Done.** The fight capture (section 3) | Visual Logger window |
| 11 | `11_git_log.png` | your commit history (section 5) | terminal |

Optional (worth points if something doesn't fit in the video): the shop UI with 8 items, the boss HP bar, a villager
at the anvil or well, the Warden's StateTree track in the Rewind Debugger (Tools → Debug → Rewind Debugger, record,
fight, stop), or the output of `py "<project folder>/Tools/AgentScripts/tests/wardentest.py" info` during the fight
(phase, act, utility inputs).

## 3. Visual Logger capture of a fight

**Done:** `Docs/Screenshots/10_visual_logger_fight.png`: a 65 s recording of the camp fight, `AIC_Bandit_C_2`
selected at 45 s with its BehaviorTree log. That recording found a real bug (bandits beside the player lost sight
and went searching, `debug.md` 25), which is now fixed.

Optional, if your teacher wants the file itself:
- [ ] Open **Tools → Debug → Visual Logger**. Press Play, click **Start** (record) in the Visual Logger, fight 2–3
      bandits (or the Warden) for 20–40 seconds, click **Stop**.
- [ ] Click a bandit's row and move along the timeline: the bottom shows its behaviour tree, EQS and path logs.
- [ ] Save the recording (Save button) as `Docs/VisualLogger/fight.bvlog`.

## 4. Video, max 5 minutes

The brief wants: **a full day in the village, the shop, Rook in a fight, the bandit squad, the Warden from start
to death.** Record each part separately (several takes are fine), then cut and join them. Clipchamp comes with
Windows 11. **Check the final length: 5:00 or less.**

- Recording: OBS Studio, or Xbox Game Bar (**Win + Alt + R** starts and stops recording of the active window).
  1920×1080, 30 fps. Keep the HUD visible (clock, gold, Rook's command).
- Play in a window you can record: Play button menu → **New Editor Window (PIE)**.
- `T` skips one game hour. `slomo 4` makes everything 4× faster (the clock too); `slomo 1` returns to normal.
- Teleport between parts off camera with `tp.py`, then start recording.
- Optional: short text captions in Clipchamp (e.g. "Suspicious → Investigate") help the grader see each feature.

| Time | Part | Show this (each item is a graded point) |
|---|---|---|
| 0:00–0:20 | World | the 5 places, the river and the one bridge. Fly over the map in the editor viewport before pressing Play (hold the right mouse button + W A S D), or play in the viewport and press **F8** to leave the player (F8 again to go back). |
| 0:20–0:50 | Morning + shop | 07:30 on the HUD; Mira's Goods is OPEN and the "Mira's working hours" board beside it shows 06:00 - 20:00 and the clock; a villager looks at you (4 m) and greets you (6 m), shown as a subtitle with the name in its colour. **E** opens the shop with 8 items; buy (stock goes down, gold on the HUD), sell (50%), try an item you can't afford ("not enough gold" line). |
| 0:50–1:50 | A full day | `T` through the day: 06–12 work at Smart Objects (fields, anvil, well), 12–14 market square, 14–18 work, 18–20 inn, 20–06 night: every villager walks to their own house (dark, lamps on). Strike near villagers: they hear combat and run home. At 20:00 Mira's Goods turns CLOSED (sign and board) and Mira says her closed line; just before 06:00 she walks back, and at 06:00 it opens and restocks (show the stock again). |
| 1:50–2:10 | Navigation | `tp.py wall`: road patrol B walks along the Old Wall and takes the drop (the Nav Link). Optional: Navmesh category on, to show tiles only around the AI. |
| 2:10–2:40 | Rook | he follows behind you; key **2** Stay, walk away, key **1** Follow: he sprints (more than 12 m); walk into him: he steps aside; his barks (entering the village, bandits ahead, ...). |
| 2:40–3:45 | Bandit squad + Rook in a fight | `tp.py camp`. Patrol; a bandit sees you briefly: Suspicious (stops 2 s, turns, bark) → Investigate (walks to your last known position); Combat: he alerts the others, only 2 melee bandits attack at once while the rest circle, the archer keeps 10–15 m, a bandit takes cover. Rook attacks your target (key **3**) and keeps 3–6 m from it. Below 30% HP Rook heals you. Break line of sight: Search (20 s), then Return. A hurt bandit with no ally within 10 m retreats at 20% HP (easiest with a road patrol, `tp.py road`). |
| — | Hiding in a bush | `tp.py camp`, walk into the big bush just inside the camp entrance on the left ("Hidden in the bush" appears). A patrolling bandit walks past and does not see you; step out and he spots you. Then show the rules: a bandit that only glimpsed you ("Huh? Who's there?") walks to the bush and finds you when he is within 3 m; one already fighting you keeps attacking you in the bush; when a fight starts, the bandits nearby run in to join it. Bushes are also at the camp entrance and beside the forest road. |
| — | Sleeping villagers | Press T until it is after 20:00, walk into a villager's house: they lie on the floor and say nothing. Press Space a few times next to them: they stand up, look at you and complain ("Hey man, it is the middle of the night, go sleep."). Wait 12 s and they lie down again. |
| — | (any combat clip) | Show the red health bar over a bandit as soon as he spots you, and over one you hit from behind; throw with RMB while running (upper-body throw); walk off the road (half speed, "Slowed because of grass") and back on; press 1 / 2 / 3 ("Rook's following" / "Rook stopped" / "Rook's attacking"). |
| 3:45–4:55 | The Warden | `tp.py gate`, walk in: the gate closes, HP bar at the top with two black lines (60 % and 30 %, where he gets angrier) and his state under it (e.g. `PHASE 1 - SLAM`). When his HP crosses a line: he screams, smashes the ground, your screen blurs for 2–3 s, then he fights on in the next phase (`PHASE 2`, later `ENRAGED`). Turn the sound on for the scream. Slam: 0.8 s telegraph, 4 m area; Charge into a wall: stunned 2 s; phase 2 (60%): Throw when you are 8 m or more away; phase 3 (30%): enrage (+25% speed), 2 bandits join (a fighter and an archer). Death: the gate opens, the reward, then Mira's shop shows the new item (Ember). |

If a part runs long, cut walking and repeats, not the features. A feature that doesn't fit can go in a screenshot
(section 2, optional row).

## 5. Git

Open a terminal in the project folder (Explorer: right-click the folder → **Open in Terminal**).

- [ ] Commit your fill-ins and screenshots:

```powershell
git add -A
```

```powershell
git commit -m "Add my design intent, progress notes and screenshots"
```

- [ ] Show the history and take the screenshot (`Docs/Screenshots/11_git_log.png`). Use `--oneline`: plain
      `git log` prints the author e-mail address, and that must not be in a screenshot.

```powershell
git log --oneline --graph --decorate
```

## 6. Build the upload files

- [ ] In the editor: **File → Save All**, then close Unreal Editor.
- [ ] In the terminal in the project folder (use your name, Latin letters, e.g. `Ali_Yilmaz`):

```powershell
powershell -ExecutionPolicy Bypass -File .\Tools\package_submission.ps1 -Name Name_Surname -Project
```

It builds two files in `Submission\`:
- `Name_Surname_Hollowmere.zip` for UZEM: `ai_design.md`, `PROGRESS.md`, `debug.md`, the `game-ai` skill folder,
  every image in `Docs/Screenshots` and the Visual Logger file.
- `Name_Surname_Hollowmere_Project.zip` for Google Drive: the Unreal project (about 6 MB), without `Binaries`,
  `DerivedDataCache`, `Intermediate`, `Saved` and `.git` (`.git` stores your e-mail address in every commit; add
  `-IncludeGit` only if your teacher asks for the repository).

It warns about FILL places left, missing screenshots or Visual Logger file, and e-mail addresses or keys in the
docs. Fix every warning and run it again until it says **No warnings.**

- [ ] Open the UZEM zip and look at every screenshot once more: no mail, chat, browser tabs or personal names other
      than yours.

## 7. Google Drive link

- [ ] Upload `Submission\Name_Surname_Hollowmere_Project.zip` to Google Drive.
- [ ] Share → General access → **Anyone with the link**, role **Viewer** → Copy link.
- [ ] Open the link in a private browser window (signed out) to check that it works.
- [ ] If the grader's editor says the **VibeUE** plugin is missing when the project opens, they can answer Yes to
      disable it. VibeUE is only the agent's build tool; the game doesn't use it.

## 8. Upload on UZEM, before Wednesday 9 December 2026, 23:59

- [ ] `Name_Surname_Hollowmere.zip`
- [ ] The Google Drive link, in the text box
- [ ] The video, max 5 min (file or link; for a link, share it as "Anyone with the link")
- [ ] The git log screenshot
- [ ] Open the submission page again and check that every file is there. Don't leave it to the last hour.

## Your submission details (fill in)

| Item | Yours |
|---|---|
| Name for the files (Name_Surname) | <!-- FILL --> |
| Google Drive link (project zip) | <!-- FILL --> |
| Video file name or link | <!-- FILL --> |
| Video length (5:00 or less) | <!-- FILL --> |
| Uploaded on UZEM (date, time) | <!-- FILL --> |

---

## Help

- Keys and places: `PROGRESS.md` → "How to play and test".
- The probes (`tp.py`, `vill.py`, `shoptest.py`, `rooktest.py`, `wardentest.py`): `Tools/AgentScripts/tests/README.md`.
- If something looks wrong in Play: stop Play, start it again. The bug list and its checks are in `debug.md`.
