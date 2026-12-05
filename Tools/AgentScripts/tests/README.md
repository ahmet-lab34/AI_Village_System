# PIE probes

Small editor Python scripts that read (and sometimes poke) the running game. The agent used them to test every
layer and to find the bugs in `debug.md`; each `Check:` line there can be repeated with them.

**How to run one:** start Play In Editor first (except `pie.py` and `btdump.py`). Then type in the `Cmd` box at the
bottom of the Output Log:

```
py "<project folder>/Tools/AgentScripts/tests/wardentest.py" info
```

(use the full path of your project folder, with forward slashes). The words after the file name are the commands,
run in order: `py ".../wardentest.py" tpw 20 info` puts the player 20 m in front of the Warden, then prints its state.

| Script | What it does | Commands |
|---|---|---|
| `tp.py` | puts the player at a named place, facing what to film or screenshot (Rook catches up by teleporting) | `list`, `village`, `shop`, `farm`, `bridge`, `wall`, `road`, `camp`, `gate` |
| `pie.py` | start, stop or inspect PIE | `start`, `stop`, `state` |
| `btdump.py` | prints a Behavior Tree with decorator and service values (debug.md 1–2) | `[tree path]`, default `BT_Bandit` |
| `vill.py` | villager activity, blackboard and Smart Object slot of every villager; set the hour; make a combat noise | `info`, `hour <h>`, `tpv <name> <cm>`, `noise` |
| `shoptest.py` | shop state, stock and gold; walk to Mira; press shop keys | `state`, `tpshop <cm>`, `interact`, `ui <code>`, `gold <n>`, `hour <h>` |
| `rooktest.py` | Rook's command, follow spot, distance, target | `info`, `fwd <cm>`, `side <cm>`, `cmd <n>`, `target <i>`, `banditinfo` |
| `wardentest.py` | The Warden's act, phase, tags, utility inputs, arena and gate | `info`, `tpw <m>`, `tpa <m> <deg>`, `hurt <n>`, `rookhit <n>`, `heal`, `dil <f>`, `proj`, `kill_player`, `shop`, `bandits` |
| `ringprobe.py` | the Warden's telegraph components (debug.md 22) | — |

`sync_tuning.py` (one folder up) is not a probe: it checks or applies the perception and EQS numbers from
DA_AITuning (`py ".../sync_tuning.py" check`), with PIE stopped.
