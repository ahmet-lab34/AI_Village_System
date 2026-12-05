---
name: game-ai
description: Rules for building, tuning and debugging the game AI of Hollowmere (UE 5.8, Blueprints only, built through MCP) - Behavior Trees and custom BT nodes, the StateTree utility boss, EQS, AIPerception, Smart Objects, gameplay tags and DA_AITuning. Use whenever a task adds or changes an AI behaviour, an AI asset or an AI number, and before saying an AI change works.
---

# Game AI rules for Hollowmere

Every rule comes from a real bug or decision in this project. The numbers in brackets point to `debug.md`.
The design is `ai_design.md` (§10 = as built). The PIE probes are in `Tools/AgentScripts/tests/`.

## 1. Design first, then build
- **Why:** the lab is graded on design intent as much as on behaviour, and an AI built without a written rule drifts. The one rule that was only in a table and never built ("Rook never steals the boss kill") was found only by comparing the design with the Blueprints [23].
- **How to check:** before building, the behaviour and its numbers are in `ai_design.md`. After building, every row of its tables maps to an asset, or §10 says what changed and why.

## 2. Every AI number lives in DA_AITuning
- **Why:** tuning must not need a graph edit. Perception radii and EQS distances cannot change at runtime in UE 5.8, so they are copied from the data asset by a script instead.
- **How to check:** new graph code reads `Tuning.*` (no literal ranges, damages or cooldowns; timings that match an animation are the only exception, see `ai_design.md` §10). After changing DA_AITuning, run `sync_tuning.py check` with PIE stopped: `mismatches left: 0`, otherwise `apply`.

## 3. Write blackboard decorators the way the runtime reads them
- **Why:** an "Is Not Set" decorator written through the tool kept the runtime test at "Is Set", so bandits stood next to the player [1]. Enum decorators saved `IntValue = 0` because only `IntValue` had been written [2].
- **How to check:** "Is Not Set" is always "Is Set" + `bInverseCondition`; enum compares set both `StringValue` and `IntValue`. `tests/btdump.py <tree>` shows them; the Gameplay Debugger shows the right branch running.

## 4. Never use an impure call inside a return, select or math operator
- **Why:** in Blueprint such a call never executes, so the function returns the default value. `IsEnemyOf` was always false and barks never played [3].
- **How to check:** bind the call to a local first, then use the local. `Tools/AgentScripts/audit_dead_calls.py` reports 0 dead calls.
- **Also:** a `bind` of pure nodes is read again where it is used, not stored, so compute it after nothing it reads has changed (a state flag tested after `set!` was always false [27]). `IsValid` is an exec macro, not a bool: use a cast with both branches and finish a task in each [26].

## 5. Signatures are strict and read back; restart the editor after renaming a parameter
- **Why:** a renamed parameter stayed on the function and broke every caller on the next editor start. The first fix only removed the visible pin, so the parameter came back after the restart [17].
- **How to check:** `hmlib.func(..., strict=True)` prints no `!!` line. Restart the editor and search the Output Log for `[Compiler]`: no lines.

## 6. Make every AI state readable
- **Why:** the player has to understand what the AI is doing, and so does the person debugging it. Every state change sets an `AI.*` gameplay tag, and every change the player should notice plays a bark subtitle.
- **How to check:** in PIE, the Gameplay Debugger (apostrophe key) shows the bandit's alert state and blackboard; a subtitle appears when a bandit turns suspicious, investigates, attacks, searches or retreats; `tests/wardentest.py info` prints the boss tag (`AI.Boss.Phase2`, `AI.Boss.Stunned`, ...).

## 7. Keep the AI fair
- **Why:** an AI that cheats feels unfair even when it is beatable. Big attacks have a telegraph (slam 0.8 s, charge 0.6 s), at most 2 bandits attack at once (tokens), investigation goes to the last known position, the archer's first arrow misses, and only the player may land the killing blow on the Warden [23].
- **How to check:** Gameplay Debugger: never more than 2 bandits in the melee branch. `wardentest.py rookhit 50` at low HP leaves the Warden at 1 HP. Telegraph screenshots as in rule 11.

## 8. Utility inputs must be honest in every state
- **Why:** the boss's brain kept computing distance and cooldowns while it slept, so its considerations read "ready to slam" a player 690 m away [21]. Wrong inputs are invisible until a selection depends on them.
- **How to check:** probe the inputs in each state: the sleeping Warden shows `DistM=99 S=0 C=0 T=0 U=0`; after waking, real values.

## 9. EQS items need navmesh projection and a path test, measured at the right context
- **Why:** unprojected donut points on a slope all failed the path test, so the archer found no spot; Rook's combat spot measured the "out of the line of fire" angle at the player instead of the target, filtered out every item, and Rook never attacked [18].
- **How to check:** run the query in PIE (Gameplay Debugger EQS category): items exist and are scored, and the winner is a sensible spot.

## 10. Smart Objects: claim, use, release, and stop the behaviour when the tree leaves
- **Why:** the engine's animation behaviour played no montage here [13], and an aborted use task freed the slot but kept the montage running [14].
- **How to check:** `tests/vill.py info`: two villagers never hold the same slot; when the hour changes, the work animation stops before the villager walks off.

## 11. Test in PIE before saying it works
- **Why:** a feature counts only if it is visible in the game. Short events are easy to miss: the boss telegraphs looked "invisible" because each probe call took longer than the telegraph [22]. Assets created while PIE runs are not found by the tools until PIE ends.
- **How to check:** every claim in `PROGRESS.md` has a probe output or a screenshot behind it. Set slow motion (`wardentest.py dil 0.12`) **before** a short event starts. Create assets with PIE stopped.

## 12. No secrets in skills, docs, the repo or screenshots
- **Why:** the repo, the zip and the video are shared. Passwords, API keys, tokens and private data must never be in a skill, a `.md` file, a commit or a capture.
- **How to check:** `git grep -n -i -E "api[_-]?key|secret|password|token"` shows only game words (the bandits' attack tokens, the `TOKENS` tables of the build scripts); `.mcp.json` holds only the local editor address. Before a screenshot or recording, close mail, chat and browser tabs.
