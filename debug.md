# Hollowmere — debug log

Real bugs met while building the AI, in the order they were found. Every entry says what was seen, how it
was found, why it happened, what fixed it, and how to check it stays fixed. Bugs 1–27 are AI bugs (22 is a false alarm, kept for its testing lesson); the
tooling bugs (editor, MCP, Python) are listed shortly at the end.

How bugs were found:
- **Gameplay Debugger** (apostrophe key in PIE): the running BT branch, blackboard values, perception and EQS.
- **Output Log** with the AI categories set to Verbose (`log LogSmartObject Verbose`, `log LogGameplayBehavior Verbose`, `log LogBehaviorTree Verbose`).
- **Python probes** run in the editor during PIE (read blackboard keys, montage state and slot claims of every AI).
- **Visual Logger** (Tools → Debug → Visual Logger) for fights: the perception and EQS entries per frame.

---

## AI bugs

### 1. Bandits stood next to the player and never attacked
- **Seen:** two bandits reached the player and just stood there.
- **Found with:** a Gameplay Debugger screenshot. The tree showed `Combat → Chase → Wait` while the blackboard said `TargetVisible = true`.
- **Cause:** the Chase branch had a Blackboard decorator "TargetVisible **Is Not Set**". Written through the tool, the node kept the runtime test at "Is Set", so Chase ran exactly when the bandit should attack.
- **Fix:** every "Is Not Set" decorator is now written as "Is Set" plus **Inverse Condition** (`aibuild.bbd(key, "NotSet")`). The runtime reads `bInverseCondition` directly.
- **Check:** Gameplay Debugger on a bandit next to the player shows the Melee branch, and the HP bar drops.

### 2. Enum decorators always compared with the first enum value
- **Seen:** villagers ran the Work branch at night; bandits in Patrol entered Combat branches.
- **Found with:** a tree dump of the decorator properties: `IntValue = 0` on every enum decorator.
- **Cause:** for enum keys the decorator saves `IntValue` from `StringValue` when the asset is saved. Only `IntValue` had been written, so it was reset to 0.
- **Fix:** write `StringValue = "NewEnumeratorN"` together with `IntValue = N` (`aibuild.bbd(key, N)`).
- **Check:** `btdump.py` shows the right `StringValue`/`IntValue` on each decorator; at 20:00 the Gameplay Debugger shows the Inn branch.

### 3. Function results that were never computed (IsEnemyOf always false, barks never played)
- **Seen:** bandits ignored the player, `Say` never barked, the attack-token decorator always failed.
- **Found with:** reading the generated graphs back (`read_graph_dsl`): the impure call inside the return node had no exec wire.
- **Cause:** in Blueprint an **impure** function used as the input of a Return node (or Select, or a math operator) is never executed, so the return value is the default.
- **Fix:** bind every impure call to a local first, then return the local. `Tools/AgentScripts/audit_dead_calls.py` scans all AI Blueprints for impure nodes with no exec input.
- **Check:** run `audit_dead_calls.py`: it reports 0 dead calls.

### 4. The AI controller lost its Behavior Tree (BBC = None)
- **Seen:** "Accessed None trying to read property BBC" and AIs that never moved.
- **Found with:** the Output Log plus reading the AIC graph: the `RunBehaviorTree` node had an empty BTAsset pin.
- **Cause:** (a) the BT asset was deleted and created again by the build script, which nulls every pin that pointed at it; (b) for villagers, `SetupBrain` was written before `BT_Villager` existed, so the pin was saved empty.
- **Fix:** trees are emptied **in place**, never deleted (`aibuild.TreeBuilder`), and the villager script creates the BT asset in its `assets` step, before the controller graph.
- **Check:** open `AIC_Villager` → `SetupBrain`: the RunBehaviorTree pin shows `BT_Villager`.

### 5. The archer ignored the team and used a plain AIController
- **Seen:** the archer stood still and was friendly to villagers.
- **Found with:** a Python probe of the spawned pawn: `AIControllerClass = AIController`, `Team = 2`.
- **Cause:** `BP_BanditArcher` is a child of `BP_Bandit`; a child Blueprint keeps its **own copy** of each class default, so changing the parent's defaults after the child existed did not reach it.
- **Fix:** shared defaults (controller class, team, auto-possess) are written to every CDO that needs them, then the actors are placed again.
- **Check:** select the archer in PIE → Details: `AI Controller Class = AIC_Bandit`, `Team = 1`.

### 6. Bandits gave up the chase too quickly
- **Seen:** bandits switched to Search while the player was still in plain view.
- **Found with:** Gameplay Debugger: `LastSeenTime` stayed at the first sighting.
- **Cause:** `LastSeenTime` was only written on the perception event (a new sight), not while the target stayed visible.
- **Fix:** `BTS_BanditSenses` refreshes `LastSeenTime` every tick while the target is visible.
- **Check:** stand in front of a bandit for 20 s: it keeps attacking, the tree never shows Search.

### 7. The archer lost sight of the player while moving to a new spot
- **Seen:** the archer turned its back on the player while walking to an EQS spot, lost sight, and searched.
- **Found with:** Gameplay Debugger: the focus actor changed to None while `Reposition` ran.
- **Cause:** the move task sets focus at Default priority and replaced the target focus.
- **Fix:** `BTS_FocusTarget` keeps the target focused at **Gameplay** priority while it is visible; the move uses strafe (`bAllowStrafe`).
- **Check:** watch the archer reposition: it walks sideways while facing the player.

### 8. Arrows blocked the archer's own line of sight
- **Seen:** the archer lost sight right after shooting.
- **Found with:** perception debug view (Gameplay Debugger, perception category): the sight trace stopped at the arrow.
- **Cause:** the projectile blocked the Visibility channel used by the sight sense.
- **Fix:** `BP_Projectile` ignores the Visibility and Camera channels.
- **Check:** the archer keeps shooting (one arrow every ~3.3 s) without losing sight.

### 9. Retreat started in any state, never ended, and was overwritten by late hits
- **Seen:** wounded bandits fled during patrol and never came back; sometimes a bandit returned to Combat in the middle of fleeing.
- **Found with:** Gameplay Debugger and the alert state shown as an `AI.State.*` tag.
- **Cause:** the retreat check ran in every state; nothing cleared it; a hit arriving after the retreat started set Combat again.
- **Fix:** retreat is only checked in Combat, the Return branch clears it, and `SetAlert` refuses to leave Retreat because of a hit.
- **Check:** wound a lone bandit: it flees, waits, walks home and re-engages.

### 10. Investigating bandits ignored a visible player
- **Seen:** a bandit sent to investigate a noise walked past the player.
- **Found with:** Gameplay Debugger: `TargetVisible = true` but the alert state stayed Investigate.
- **Cause:** escalation only happened on a new perception event; a target that was already seen did not send one.
- **Fix:** `BTS_BanditSenses` re-judges the current sight every tick, so Investigate escalates to Combat.
- **Check:** make a noise (attack near the camp), stand in the open: the investigating bandit switches to Combat.

### 11. A villager blackboard showed Home while the controller said Work
- **Seen:** after possess, `Activity` on the blackboard stayed Home and the villager stayed at home.
- **Found with:** Python probe printing `CurActivity` (controller) and the BB key side by side.
- **Cause:** a race. `BTS_VillagerSchedule` has *Call Tick on Search Start*, so it ran `SetActivity` the moment the tree started, before `SetupBrain` had stored the blackboard component. The write went nowhere; the next ticks saw "no change".
- **Fix:** `SetupBrain` calls `UseBlackboard`, fills every key, and calls `RunBehaviorTree` **last**.
- **Check:** at 07:30 every villager's blackboard shows `Activity = Work` within one second.

### 12. "Accessed None: GetPlayerPawn" on the first schedule tick
- **Seen:** a Blueprint runtime error in the log right at PIE start.
- **Found with:** Output Log (the error names `CatchUp` and `GetPlayerPawn_ReturnValue`).
- **Cause:** the first schedule tick happens when the tree starts, before the game mode has spawned the player pawn.
- **Fix:** `Decide` only calls `CatchUp` when the player pawn is valid.
- **Check:** no "Accessed None" lines in the log after PIE start.

### 13. Villagers never played their Smart Object animation
- **Seen:** villagers walked to the anvil or the field and stood there, or walked between field slots, without animation.
- **Found with:** the Output Log with `LogSmartObject` at Verbose. Each claim reached "Start using" and was followed by "Released using" **in the same frame**, then the slot was claimed again three frames later. A probe that called the behavior directly also played nothing, while `PlayAnimMontage` on the same villager worked.
- **Cause:** the engine's `GameplayBehavior_AnimationBased` returned without playing the montage in this setup, so every use ended at once and the BT looped.
- **Fix:** our own Blueprint behavior `BP_GB_UseSlot` (config `BP_GBC_UseSlot`: montage, play rate, face forward). It plays the montage, loops its section onto itself, turns the villager toward the object, and stops the montage in `OnFinishedCharacter`. All five Smart Object definitions use it.
- **Check:** at 08:00 the smiths hammer, the farmers crouch in the field and Lina works at the well. In the log, "Start using" and "Released using" are about 40 s apart (the BT time limit).

### 14. The work animation kept playing after the villager left
- **Seen:** villagers walked to the market at 12:00 (or fled from a fight) still playing the hammer or crouch animation.
- **Found with:** a probe printing each villager's current montage while the activity changed, plus the log: the slot was "Released" 40 ms after the combat noise, but the montage stayed.
- **Cause:** when the BT aborts the engine use task (time limit, flee, schedule change), the task frees the slot but does not end the gameplay behavior, so `OnFinished` never runs.
- **Fix:** every activity branch of `BT_Villager` starts with the engine task `BTTask_StopGameplayBehavior` (wrapped in Force Success, because it fails when nothing is running). It ends the old behavior, which stops the montage.
- **Check:** set the clock to 11:58 (T key or `vill.py hour 11.97`): at 12:00 the villagers stop working and walk to the market without the work animation.

### 15. The farmers took six game hours to walk to work
- **Seen:** farmers left home at 06:00 and reached the field after midday.
- **Found with:** measuring: village → farm is about 311 m; at 160 cm/s that is 194 s, or 6.5 game hours (1 game hour = 30 s).
- **Cause:** a true-scale walk on a 12-minute day.
- **Fix:** an **AI LOD catch-up**. When a villager is not on screen (`WasActorRecentlyRendered`), is more than `CatchUpDistance` from its destination and more than `CatchUpPlayerDistance` from the player (and so is the destination), `CatchUp` moves it to a reachable point near the destination. Seen villagers always walk.
- **Check:** stay in the village at 06:00: the farmers walk out of view and are working at the farm a few seconds later.

### 16. Villagers could not path to the farm or the market
- **Seen:** "MoveTo failed" for far destinations; villagers stood still at home.
- **Found with:** the Gameplay Debugger navmesh view: navmesh only existed in circles around pawns.
- **Cause:** the navmesh is built only around navigation invokers (every pawn carries one, 30 m), so the far end of a long route had no navmesh.
- **Fix:** static `BP_NavAnchor` actors (a navigation invoker each) along the village → farm road and at both ends.
- **Check:** Gameplay Debugger navmesh view (or `show Navigation` in the viewport) shows a navmesh band along the road.

### 17. After an editor restart, Blueprints failed to compile and PIE was blocked (fixed twice)
- **Seen:** at PIE start, a "Blueprint Asset Compilation Errors" dialog (BPC_Barker, AIC_Bandit, AIC_Villager). Every MCP call hung while it was open. After the first fix the same errors came back on the next editor start, now also for AIC_Rook and BP_Warden, and building BP_Warden failed halfway with the same message.
- **Found with:** the Output Log: "Could not find a pin for the parameter Event of PickLine" and "… TagName of SetAIState". A signature probe after the restart showed `SetAIState(TagName, Tag)` and `PickLine(Event, EventName, …)` again, although the first fix had printed "removed stale param" for both.
- **Cause:** a parameter had been renamed (`Event` → `EventName`, `TagName` → `Tag`) and the signature helper only **added** parameters, so the old one stayed. The first fix removed it with `BlueprintService.remove_function_parameter`, which drops the visible pin but not the entry node's saved pin list (`UserDefinedPins`). The Blueprint compiled and saved without the parameter, and the editor rebuilt it from that list on the next start. Call nodes saved without the pin then failed to compile. The helper never read the signature back, so nothing showed it.
- **Fix:** `hmlib.func(..., strict=True)` now removes stale parameters with the engine tool `BlueprintTools.remove_function_param` (it edits the saved list) and prints `!!` if a stale parameter is still there afterwards. All 54 Blueprints were recompiled and saved, then the editor was restarted.
- **Check:** restart the editor, open the Output Log, search for `[Compiler]`: no lines (2026-12-05 after the restart: 0 lines, Map check 0 errors).

### 18. Rook never attacked on "Attack my target"
- **Seen:** command 3 with a bandit targeted: Rook's state tag said `AI.Rook.Attack`, the blackboard had the target and `TargetVisible`, but he stood beside the player and never shot.
- **Found with:** a Python probe printing Rook's blackboard every 1.5 s (target set, Rook not moving), then the Gameplay Debugger EQS view: `EQS_RookCombatSpot` returned no item, so the Attack sequence failed at its first task and the tree fell through to Follow.
- **Cause:** the "out of the player's line of fire" Dot test measured the angle **at the player** (player→target vs player→item, keep below 0.85). With the target 20 m away, every point 3–6 m around it lies within ~15° of that line (dot > 0.96), so every item was filtered out.
- **Fix:** the angle is measured **at the target**: target→player vs target→item, keep below 0.5. That removes the points between the player and the target at any distance.
- **Check:** target a bandit 15–25 m away and press 3: Rook moves to a spot 3–6 m from the bandit, to the side, and its HP drops by 8 per shot.

### 19. Rook was never on screen while following
- **Seen:** in every screenshot of normal walking Rook was missing, although the probe showed him 5 m from the player.
- **Found with:** comparing the probe's positions with the camera: the follow spot was behind the player's shoulder line and about 5 m out, which is outside the camera's view when the camera sits ~4 m behind the player.
- **Cause:** `EQS_FollowSpot` only scored "closest to Rook", so he kept the spot behind the player that he reached first.
- **Fix:** two more score tests: beside the player beats straight behind (absolute Dot value, inverse), and closer to the player beats far (Distance, inverse). The closest-to-Rook score now has half weight.
- **Check:** walk forward and stop: Rook stands 2.5–3 m to the player's side, visible at the edge of the screen.

### 20. Rook stood still when the player was inside a house
- **Seen:** the player entered a small house; Rook stayed 25 m away and did not move.
- **Found with:** a probe printing `FollowCandidate` every second: it stayed unset. A screenshot showed the player inside a house.
- **Cause:** inside a small room every follow point fails the "visible from the player" trace, so the EQS service clears its key. The hysteresis then had no new spot and kept the old, far one.
- **Fix:** with no EQS winner, `AIC_Rook.UpdateFollowSpot` uses a point `RookFollowMin` from the player on Rook's side; MoveTo finds the nearest reachable point.
- **Check:** walk into a house: Rook comes to the door or inside and waits close to the player.

### 21. The sleeping Warden said it was ready to slam a player 690 m away
- **Seen:** after the player died and respawned in the village, the probe on the sleeping Warden (Guard act) showed `DistM = 688`, `SlamReady = 1`, `ChargeReady = 1`.
- **Found with:** `wardentest.py info` in PIE. It prints the exact properties the utility considerations of `ST_Warden` read.
- **Cause:** `STT_WardenBrain` is a global task, so it ticks in every state, Dormant included. It kept measuring the distance to the `Target` of the last fight and comparing the clock with that fight's cooldown times. Nothing attacked (the Fight state needs `bAwake`), but the inputs of every consideration were wrong while the boss slept.
- **Fix:** `Think` computes only when the Warden is awake and has a living target. Otherwise it writes `DistM = 99` and every ready flag 0. (`Wake` already restarts the cooldown clocks for each new fight.)
- **Check:** start PIE and probe the Warden before the fight: `DistM=99.0 S=0 C=0 T=0 U=0`; after waking, real values; after the player dies, 99 and zeros again.

### 22. The slam disc and the charge lane never showed in screenshots (false alarm: test timing)
- **Seen:** PIE screenshots taken during Slam and Charge showed no red disc or lane, although the probe said the act had started.
- **Found with:** a component probe (`ringprobe.py`): the disc held its end-of-telegraph scale, so the code had run. Forced visible, it rendered in the right place; calling `StartAct` directly made it visible.
- **Cause:** not a game bug. Each probe or screenshot call takes about a second, and the telegraphs last 0.8 s (slam) and 0.6 s (charge). Even the slow-motion command arrived after the telegraph had ended.
- **Fix:** tests set slow motion (`set_global_time_dilation 0.12`) **before** the attack starts, then wait for it. Both telegraphs then show as emissive red shapes that also read at night.
- **Check:** `wardentest.py dil 0.12`, stand 5 m in front of the awake Warden, take a screenshot when `ACT=Slam`: the red disc grows under it. For the video, record at normal speed: the telegraph is visible to a player, it is just shorter than a tool round trip.

### 23. Rook could take the Warden's last hit (a design rule that was never built)
- **Seen:** not in play yet; found before it could happen. `ai_design.md` §4 says the Warden ignores lethal damage that does not come from the player, but `BP_Warden.OnModifyDamage` only handled the dormant and stunned cases.
- **Found with:** a review of the design tables against the built Blueprints while writing the docs.
- **Cause:** the rule sits in the companion's table, not in the boss's, so it was missed when the Warden was built.
- **Fix:** `OnModifyDamage` caps any hit whose causer is not the player at `HP − 1`. Projectiles pass their shooter as the causer, so a player bolt still counts as the player's.
- **Check:** PIE test (`wardentest.py`): Warden at 10 HP, Rook hits for 50 twice → 10 → 1 → 1, not dead. The player hits for 5 → dead, +250 gold, Ember unlocked.

### 24. Mira's Goods said OPEN but Mira was not there and said it was closed
- **Seen:** by the user in play: the sign said OPEN, but at the stall there was no Mira, and she said the shop was closed.
- **Found with:** a PIE probe of the shop state (`IsOpen`, `VendorReady`, Mira's distance to the stall) while skipping hours.
- **Cause:** Mira left home only at opening time and the walk takes about 35 game minutes, so the sign turned OPEN while she was still on the road. The sign only checked the hour, not whether Mira was there. A second bug turned up while fixing it: an `IsValid` branch inside `Init` ended the exec chain, so the sign state and the hourly timer never started.
- **Fix:** on the user's request the shop is now open 06:00–20:00 (closed only at night). Mira leaves `ShopCommuteLead` (1 game hour, DA_AITuning) early; if the game starts in her working time she is placed at the stall (`PlaceVendor`, its own function so `Init` keeps going). The sign now shows OPEN only with Mira at the stall, BACK SOON when she is away during the hours, CLOSED outside them. A "MIRA'S WORKING HOURS" board beside the stall shows the hours, the clock and the state.
- **Check:** PIE: at 07:30 Mira is 1 m from the stall, sign OPEN, board "06:00 - 20:00 / Now 07:30 / OPEN". Skip to 21:00 → CLOSED on both, Mira walks off. Skip to 04:57 → at 05:48 she is 7 m away and walking in, at 06:40 she is at the stall and the sign is OPEN.

### 25. Bandits standing next to the player lost them and started searching
- **Seen:** while recording the camp fight for the Visual Logger: four bandits crowded around the player, and two of them barked "Where did they go?" / "Check behind the crates" and walked off to search, 1–2 m from the player.
- **Found with:** the **Visual Logger** (`Docs/Screenshots/10_visual_logger_fight.png`): at 45 s `AIC_Bandit_C_2`'s BehaviorTree log shows `Investigate` deactivated and the `Search` branch allowed by its Blackboard condition, during the fight. A PIE probe of every bandit's sight sense then showed `Bandit_Camp_2` at 1.0 m with the player known but not currently seen, and `Bandit_Camp_3` at 1.7 m in Investigate, having never seen the player.
- **Cause:** sight in UE is a cone plus a line trace. At point-blank range in a crowd (1) the player is easily beside or behind a bandit, outside its 70° half-angle cone, and (2) the trace from its eyes hits another bandit's mesh (character meshes block the Visibility channel). Sight was lost, `TargetVisible` went false, and after the grace time the BT moved on to Search.
- **Fix:** three new DA_AITuning fields on the bandit sight config: `BanditAutoSeeRange` 400 cm (`AutoSuccessRangeFromLastSeenLocation`: a target that stays within 4 m of where it was last seen stays seen, with no trace), `BanditSightBackOffset` 120 cm and `BanditSightNearClip` 80 cm (`PointOfViewBackwardOffset` / `NearClippingRadius`: the cone's apex sits 1.2 m behind the eyes, so a target beside the bandit is inside the cone; only a small spot right behind its back is clipped). `09_bandits.py perception` sets them, `sync_tuning.py` checks them.
- **Check:** the same camp fight, sampled every 10 s for 40 s: every bandit within 1.5–3 m stays in Combat (alert 3) with `TargetVisible` true, and nobody barks the search lines. `sync_tuning.py check`: 0 mismatches.


### 26. A suspicious bandit stayed Suspicious forever after the player hid
- **Seen:** while building the bush rules: a bandit glimpsed the player at 13 m, the player stepped into a bush, and the bandit stood still in Suspicious for more than 8 s instead of investigating.
- **Found with:** a PIE probe of its blackboard every 0.7 s: `AlertState` 1, `TargetVisible` false, `LastKnownLocation` on the player, nothing changing.
- **Cause:** the new `BTT_ResolveSuspicion` code used `IsValid` inside an `if`. In the graph language `IsValid` is the macro with two exec outputs (Is Valid / Is Not Valid), not a pure bool, so the `if` had no exec input and everything after it, including `FinishExecute`, never ran. The task never finished.
- **Fix:** the target check is a cast with both branches written out (`:then` investigate where it was last seen, `:CastFailed` investigate the noise), and each branch calls `FinishExecute`.
- **Check:** the same test: Suspicious → Investigate after 2 s, walks to the spot in the bush, finds the player at 1.4 m → Combat.

### 27. The squad was never called into the fight
- **Seen:** a bandit found the player in a bush and fought, but the bandits 16–18 m away only came to investigate the alert shout.
- **Found with:** a PIE probe calling `AlertAllies` by hand: the nearby bandits joined at once, so the function worked and was not being reached from `SetAlert`.
- **Cause:** `SetAlert` kept "this bandit starts a fight" in a `bind` of `(!= @Alert 3)` and used it after `(set! Alert NewState)`. A bind of pure nodes is not a stored value: the graph reads it again where it is used, and by then `Alert` was already 3, so the test was always false.
- **Fix:** the shout and the squad call both happen before `Alert` is set, each in its own `if`.
- **Check:** fresh PIE, `SetAlert(3)` on one camp bandit: the two bandits 16 m away switch to Combat in the same frame, the two at 24–27 m stay on patrol (`AlertNoiseRange` 20 m).
---

## Tooling bugs (editor, MCP, Python)

| Seen | Cause | Fix |
|---|---|---|
| The Gameplay Debugger panel was missing from every editor capture | The capture tool grabs the viewport without the debug text canvas | `Shot showui` from the player controller saves the whole frame with the GDT panel to `Saved/Screenshots`; aim at the AI and run `EnableGDT` twice to change the selected AI |
| The Visual Logger could not be saved to a file from a script | In 5.8 `VisLog record` / `stop` only fill the open window; writing a `.bvlog` needs the window's Save button or `-EnableAILogging` at launch | Recorded into the window (`VisualLoggerLibrary.enable_recording`), brought the window to the front and saved a screenshot of the fight; the `.bvlog` is saved by hand |
| Editor crash "World Memory Leaks" when making a new level | A probe script kept world references in Python globals | Every script runs inside `main()`; nothing global holds UObjects |
| Editor restart blocked by a "Restore Packages" dialog | Crash recovery data | Moved the restore data to a backup folder before relaunch |
| A second editor started by mistake | PowerShell table formatting hid the running process | Check processes with separate, simple output |
| Smart Object classes missing in Python | Plugins enabled after the editor started | Restart the editor after changing the `.uproject` |
| `Could not set value "TargetActor" on pin KeyName` | Blackboard KeyName pins are by-reference, a literal cannot be typed in | The DSL wraps names in `MakeLiteralName` |
| Python calls stopped after 30 s | Editor Python time limit | Build steps are split into jobs with a 16 s budget that resume |
| New assets "not found" by the Blueprint tools | They were created while PIE was running | Create assets with PIE stopped |
| Large inline scripts were read as a file path | MCP argument handling after a restart | `mcp.py` sends a short loader that reads the script from disk |
| Git Bash turned `/Game/...` into a Windows path | MSYS path conversion | `MSYS_NO_PATHCONV=1` |
| `Could not set value "MIRA'S GOODS<br>OPEN" on pin Value` (shop sign) | TextRender `SetText` takes its text by reference, like the KeyName pins | The text comes from a `MakeLiteralText` node |
| The shop sign sat on the ground at the stall centre and ignored its 3.3 m offset | The first component added to an empty Actor Blueprint became the root, and a root ignores its relative location | `11_shop.py` adds a plain `Root` scene component, makes it the root and attaches the sign to it; the placement step prints the sign's world position |
| A test script could not give the player gold: `Gold cannot be edited on instances` | Blueprint variables that are not instance-editable cannot be set from Python during PIE | Tests call the game's own function (`AddGold`, `SkipHours`) instead of setting the variable |
| `bObserveBlackboardValue is not editable` when building Rook's follow MoveTo | The tool treats that MoveTo flag as derived state | Not set; the follow sequence loops (MoveTo, Wait 0.3) and picks up the newest spot each loop |
| `Unreachable code after branch` in BP_Warden `OnSetup`/`OnDeath` and BP_BossArena `Finish` | In the graph text a cast's `:then`/`:CastFailed` branches end the exec chain, so lines after the cast never run | The cast is the last statement; code needed on both paths is written in both branches (`OnDeath` ragdolls in both) |
| `Class\|BPHMCharacter\|IsAlive does not exist` while building BP_Warden | Inside a child Blueprint the parent's functions are listed as `CallFunction\|...`, also when called on another object | `(CallFunction\|IsAlive :self @Target)` |
| `AIC_Warden` graph failed on `$STARTLOGIC` | The script's token table had no entry for the StateTree component's Start/Stop Logic nodes | Looked up the node ids (`AI\|Logic\|StartLogic`, `AI\|Logic\|StopLogic`) and added them to the table |
| A thin object floated in the sky over the village | `BP_Lamp`'s post was its first component, so it became the root. Its 3x height scale stretched the head and lifted head and light to 9 m. After the fix, the placed lamps kept the old root scale (0.15, 0.15, 3) as their actor scale and turned into 9 m needles | A plain `Root` scene component; the 14 placed lamps reset to scale 1. Found by tracing from the screen point into the world and listing actors near the ray; a root audit of all 26 actor Blueprints found no other case |
| `sync_tuning.py` read two EQS radii as missing | `EnvQueryService.get_query` leaves out properties that still have the class default (donut inner 300, outer 1000) | Those values are read one by one with `get_property_value` |
| OBJ meshes imported as separate "Trunk"/"Leaves" assets | Interchange splits every OBJ group into its own mesh | One `g` group per file plus `usemtl` for the material slots; the stray assets were deleted |
| `CollisionProfileName` could not be set on components | It is not a direct component property | Set through `BodyInstance` `(CollisionProfileName="...")` (`hmlib.collision`) |
| The `OnHourChanged` dispatcher had three `Hour` inputs and its call node failed to connect | Re-running the step added the parameter again each time | `hmlib.dispatcher()` deletes and recreates the dispatcher; the call passes `:Hour h` by name |
| A utility consideration cannot be bound to the brain task's output | The StateTree tool binds consideration inputs only to the context actor or a root parameter | `STT_WardenBrain` writes `DistM` and the ready flags onto `BP_Warden`; the considerations bind to `Actor.DistM`, `Actor.SlamReady`, ... |
| New enemy health bar widget was empty and in world space on every placed character | Placed level instances keep the component values they were saved with; a component added to the parent Blueprint later shows up on them with engine defaults (no widget class, World space, 500x500), as with the shop board | `SetupHPBar` sets the space, size, offset and widget on the component at BeginPlay instead of relying on the template |
| The throw montage did not play at all | (1) `set_slot_name` was given `DefaultGroup.UpperBody`; the montage needs the bare slot name `UpperBody` that the ABP slot node uses. (2) The throw step deleted and recreated `AM_Throw`, which left BP_Player's PlayAnimMontage node pointing at the deleted asset | Bare slot name; `07_input_anim.py throw` now updates `AS_Throw` / `AM_Throw` in place (poses always read from MM_Idle) and BP_Player's graph was rewritten once |
| The layered blend's bone filter could not be set | `configure_node` rejects `LayerSetup` and `Node.LayerSetup` | Pass the whole inner struct: property `Node`, value `(LayerSetup=((BranchFilters=((BoneName="spine_01",BlendDepth=0)))))` |
| The player could not walk or look; mouse buttons, E, T and 1/2/3 worked | The input event nodes were created by name, and the MoverExamples plugin also has `IA_Move`, `IA_Look` and `IA_Jump`. Those nodes bound the plugin's actions, which `IMC_Hollow` does not map, so they never fired (the plugin's `IA_Move` is Axis3D, which also explains the extra Vector-to-Vector2D node). Found by pressing real keys in PIE: T skipped an hour, W did nothing; the node spawner's tooltip named the plugin asset | Every input event node is bound to `/Game/Hollowmere/Input/<action>` with `configure_node(..., "InputAction", ...)` and refreshed (also in `08_characters.py`); W moved the player 7 m in a PIE test |
