# 2026-12-30: does the net see the same thing in training and in play? (pikapro, doubles Reg M-D)

Branch `feature/pikapro-human-start`, main folder, no worktrees. Nothing here changes a default, touches the final-test teams, or starts a run over 30 minutes (two 25-minute retrains and an 11-worker playout test were the only long jobs; the long stage (a) run and stage (b) were not started). Data files: `results/data/2026-12-30-parity/`. Raw replays (93 MB) and datasets stay under `vendor/` (gitignored).

## 1. The Reg M-D download (10,000 games)

`human_audit_regmd.py` (stdlib, `regmd_audit.json`): the downloader had exited normally.
- 10,000 replay files, **9,983 complete**, 17 broken (no `|start` line: the log is cut), **0 duplicates, 0 without an open team sheet, 0 temp files**; 10,000 distinct Bo3 set ids, so every set contributes exactly one game and the split by set hash (test `%20==0`, validation `==1`) is trivially respected: **test 4.7%, validation 5.0%, train 90.2% of decisions**. Same set, same side of the split, by construction.
- 960 games (9.6%) ended by forfeit (no value target is taken from them, as before). Median 7 turns.
- Rating (the downloader takes the highest first, rated games only): min 1131, p10 1151, **median 1356**, p90 1569, max 1869; 2,721 below 1200, 2,295 above 1500. Dates 2026-12-15 15:36 to 2026-12-29 16:23 UTC.
- Conversion (12 workers, 26 s): 9,983 games converted; 34 player-sides gave no decisions (the 17 broken games); read errors 0. **209,326 decisions** at the first conversion, **210,028** after the fixes below (kind share: preview 9.5%, move 74%, replace 16%; 2,086 mid-turn pivot decisions).

## 2. Closing the input gap

Earlier finding: the same position built from a log and built live gave the same top choice in only 71% of positions (29% different). I rebuilt the comparison (`dbl_input_parity.py`: a net plays 100 engine battles; every decision's live observation is kept; the converter then builds the observation for the same positions from the battle's own log; `dbl_parity_groups.py`: which input groups differ, how often, and how much agreement is gained if only that group is matched).

**Ladder** (top choice, 25-minute net, 100 battles; positions "padded" are those where the log never shows which of the unseen bench the player brought, so the true bench cannot be reconstructed):

| step | all positions | whole team visible |
|---|---|---|
| start (log-built stats absent live, Seat log-index bug) | 53.1% | |
| live net given the same *estimated* stats the training data has (`human` view) | 53.2% | |
| **bug: `Seat` passed a line count to `Battle.log(start=)`** (needs an event index) | 73.9% | |
| live session gets no team text (it read the exact EV/natures) | 73.3% | |
| preview request replayed, padded flag | 74.7% | 77.2% |
| memory order bug in the parity script, PASS label for empty slots, pivots, fainted mons' stats, Mega ability | 84.6% | 87.6% |
| Fake Out/First Impression disabled after the first move | 86.9% | 89.5% |
| fainted mon keeps its slot, position swaps (Ally Switch), Commander | 91.2% | 94.6% |
| consumed items, changed abilities | 92.5% | 95.6% |
| previous action as a log shows it (turn-over, redirects) | 94.3% | 97.5% |
| **final code** (nickname fix, `res` input, 100 fresh battles) | **95.4%** | **96.9%** (2,586 of 2,839 positions) |

Noise between runs is about +-1 point (the policy changes the battles). **Result: 95.4% overall, 96.9% where the whole team is visible; the aim was 95%.**

Real bugs found and fixed (each changed the agreement):
1. `Seat` event/line-index bug (largest: +20 points). It also affected `dbl_switch_test.py` (see section 8).
2. Nicknamed Pokemon were not tracked in the converter (HP, faint, "acted" were lost; padded share inflated 31% -> 7.3%/11.5%, see below).
3. Missing pivot decisions (U-turn/Parting Shot/Volt Switch replace samples), PASS label for empty slots, fainted mon's slot and Ally Switch position swaps, Commander, Mega abilities, consumed items and changed abilities, Fake Out disabled state.
4. The parity script concatenated the two memory rows in the wrong order (a measurement bug, not a training bug).

**Input groups still differing (non-padded positions, final code; share of positions, agreement gain if only that group were matched):** legal-choice mask 5.3% (+1.2 points; the engine's `trapped`/`maybeTrapped` flags are not in any log: a human-only legal switch appears in the log-built mask), own move descriptions 4.5% (+0.3), protect chain/choice lock 3.4% (+0.2), move disabled 3.6% (+0.2), previous action 2.6% (+0.1); everything else under +0.1 (HP, RISK, BENCH, LATER and memory differ in many positions only by small amounts, mean difference 0.01-0.04). The rest of the gap to 100% is these, plus padded positions.

**Padded positions in the real data** (after the nickname fix): Reg M-D 7.3% of decisions, VGC-Bench 11.5% (it was 31% before the fix). For those positions the net trains on a guessed bench (`HC_PAD_MODE=drop` was measured, no clear difference). In the live comparison they agree 80.2%.

**Own stats no log contains:** both sides use the same estimate (`human_convert.estimate_stats`: 32 points in the favoured attack stat, Speed 32/14/0 by nature, rest HP then Defence; HP from the shown percentage; PP 8/8). Live: `Seat(view="human")` (env `DBL_REQUEST_VIEW=human`) gives the net exactly these; `view="real"` keeps the true stats behind a setting. Both are evaluated below.

## 3. Match inputs, no retraining (the 25-minute net, same 100 hourly pairs)

| path | games | win rate vs simple_heuristics |
|---|---|---|
| VecEnv (the original 19.2% measurement) | 2,000 | 19.2% [17.1, 21.4] |
| text-channel seat, real stats | 10,000 (5 seeds) | 20.2% [18.3, 22.1] |
| text-channel seat, matched human view | 10,000 (5 seeds) | 20.1% [18.2, 22.0] |

Matched view minus real view, paired by team pair: **-0.1 [-1.2, +0.9]**; matched view minus the 19.2%: **+0.8 [-1.0, +2.6]**. Matching the inputs does not move the win rate. (The seat path is slightly more generous than VecEnv, but the difference is within noise.)

## 4. Attacking its own partner

Human rates (`human_partner_rate.py`, per move; "single-target" = a move that hits one Pokemon and the log names the partner):
- Reg M-D (9,983 games): single-target at the partner **0.141% [0.114, 0.171]** of moves (winners 0.218%, losers 0.049%), a spread move that also hits the partner 0.043%; 1.0% of player-games contain one. VGC-Bench: single-target 0.064%, spread 0.478%. (Spread moves hitting the partner are mostly Earthquake/Surf-type and often deliberate.)
- The 25-minute net: single-target 0.45-0.52%, spread 0.67-0.75% per move: **3 times the human single-target rate**.

Hand-check of target handling (`dbl_target_audit.py`, `target_audit.md`): **(A)** 400 Reg M-D replays, both players, 8,492 move choices: the training label is decoded back into (move, target, Mega) and compared with the log's move line. **(B)** 80 live games, 822 choices: net's choice -> command string -> simulator log line. Coverage: both sides, both slots, plain turns and turns after a faint, switches. The report lists 12 human and 10 live sampled turns (22 hand-checkable lines, 2 more than asked), and the full counts by (side, slot, target kind, context).
- **Live: 0 unexplained mismatches of 822.** 3 were executed against a different target than chosen, each with a Follow Me / Rage Powder / Lightning Rod / Storm Drain / Spotlight or a faint that turn.
- **Labels: 23 of 8,492 differ** (first pass 115; the rest were audit lookup problems with nicknames and Floette's forme, and Expanding Force, which hits all foes in Psychic Terrain). What is left: 9 moves that fizzled at an empty slot (`[notarget]`), the label has no resolvable target; 8 lookup failures of the audit's species map; 3 where the label's move index differs from the move played (Ceruledge/Basculegion, 0.04%); Ally Switch is labelled with a foe target code (the engine ignores the target for a self move). **No target mix-up in the labels or in the command that reaches the simulator**; fixed: the nickname tracking and the converter's use of position swaps. So the net's 3x partner-attack excess is its own habit, not a pipeline error.

## 5. Repeated bad moves

Before: the net had **no input saying the last move failed, missed, was blocked or hit an immune target** (only the Protect-chain counter and the memory's HP summaries; the Protect chain is identical live and from logs, parity-checked). Added the `res` input (`human_convert.window_results`, 14 flags: per slot moved / hit a foe / missed / failed / immune / protected / cannot move, from the log lines since the last decision) built by the **same pure function** in training (log window between a player's decisions) and live (`Seat.win_lines`). The training data has the column (`res`), the net has `use_res`.
- Repeated Protect (a Protect-like move by a Pokemon that Protected the previous turn): **humans 13.7% (Reg M-D), 6.7% (VGC-Bench) of their Protects; the net 36-37%, with and without `res`** (the 25-minute net 43%). So seeing the last move's outcome did not cure it; the net still does not use the Protect chain. The playout test (section 8) says this costs about 5 points in those positions.

## 6. Two short retrains (25 minutes of training each, fixed inputs, same settings/split as the 19.2% net)

The 19.2% net could not be reused (the training data changed: nickname fix, pivots, PASS labels, `res`). `human_train_a2.py` gained `--p1-minutes` (cap for phase 1, then a final evaluation and phase 2) and `--md-test`; a capped run is evaluated once more at the cap so the last minutes count.
- **Net 1**: 25 minutes, VGC-Bench only (1,770,690 decisions from 88,903 games, `ds_v3`), seed 1.
- **Net 2**: 25 minutes total: 15 minutes VGC-Bench, then 10 minutes Reg M-D (75%) mixed with VGC-Bench (25%) at lr 1.5e-4 (210,028 decisions, `ds_md3_md`).

**Against simple_heuristics** (100 hourly pairs x 5 seeds, 1,600 games per seed = 8,000 games per net; text-channel seat, matched view; paired by pair):

| net | win rate | paired vs the 19.2%-era net (seat path 20.1%) | paired vs Net 1 | partner single-target / spread (per move) | repeated Protect |
|---|---|---|---|---|---|
| 25-min net (old inputs) | 20.1% | | | 0.45-0.52% / 0.67-0.75% | 43% |
| **Net 1** (VGC-Bench only, `res`) | 20.8% | +0.8 [-1.7, +3.4] | | 0.55% / 0.70% | 36.1% |
| **Net 2** (finishes on Reg M-D) | 21.7% | +1.6 [-1.0, +4.3] | +0.9 [-1.8, +3.6] | 0.43% / 0.90% | 37.2% |

(Net 2 had 10 engine fallbacks in 8,000 games; Net 1 none. All three differences include 0.)

**Held-out** (trainer's test split by set; whole turn = both slots exactly; baseline = most common choice):

| | VGC-Bench test (89,292 decisions) | Reg M-D test (9,920 decisions) |
|---|---|---|
| Net 1, sheet hidden | turn 28.8% (baseline 23.4%), preview 6.5%, opponent's move 19.6%, switch rate net 16.4% / humans 16.1% | turn 27.6% (24.0%), preview 2.0%, opp. move 19.5%, switch 16.4% / 17.3% |
| Net 1, sheet shown | 28.7%, preview 6.1%, opp. 19.7% | 27.5%, preview 1.7%, opp. 19.2% |
| Net 2, sheet hidden | 27.9% (23.4%), preview 5.3%, opp. 18.6%, switch 17.0% / 16.1% | **34.0%** (24.0%), preview **28.2%**, opp. 24.8%, switch 20.6% / 17.3% |
| Net 2, sheet shown | 27.8%, preview 5.0%, opp. 18.7% | 34.1%, preview 29.4%, opp. 25.1% |

Reading: finishing on Reg M-D lifts held-out accuracy on Reg M-D by about 6 points (the preview match from 2% to 28%: Reg M-D teams and brings recur, so part of this is a lookup of the metagame's bring patterns, not play skill) and costs about 1 point on VGC-Bench. **The win rate vs simple_heuristics did not move significantly.** The sheet input barely changes anything (a net that was trained with it half the time).

Validation curves (joint match): Net 1 28.4% at 4 min, 29.4% at 12, 29.9% at 24: **flat after the first 4 to 8 minutes.** Net 2 phase 2: 32.4% to 32.9% in 6 minutes.

## 7. Pass rule for the long stage (a) run (tighter; other rules unchanged)

Written before the long run. The long run's net must **beat the best 25-minute net on the same games**: against **Net 2** (21.7%), paired, the same 100 hourly pairs x 8 games x 5 seeds, matched view, **the lower end of the 95% CI of the paired difference must be above 0** (`dbl_seat_eval.py ... --seed 777..781`, then `dbl_paired_report.py NET2_5seeds.json NEW_5seeds.json`). The older rule against the 26-minute net's 17.0% is superseded. Rules 2 (held-out table, both datasets, sheet shown and hidden), 3 (vs our bot), 4 (guards) and 5 (stage (b) rules) of section 12 of the 2026-12-29 note stay. Add: the partner-attack and repeated-Protect rates are reported next to the humans' (0.14% and 13.7% on Reg M-D).

## 8. The switch and repeated-Protect test, re-run

The 2026-12-29 corrections (+0.5 switch, +2.7 Protect) were computed with the `Seat` that still had the log-index bug (it dropped or repeated log lines in replayed positions). Full re-run, fixed seat, new positions (`dbl_switch_test.py` gen/stage1/confirm, same seeds and sizes, 11 workers, overnight net `final_ema.pt`, hourly pairs only; `switch_test_v4.json`):

| | before (first, `+1.5`/`+5.9`) | wrong (corrected-seat, bugged) | **now** |
|---|---|---|---|
| voluntary-switch positions: mean gain best - net (n=560) | +1.5 [0.0, +3.1] | +0.5 [-0.9, +2.0] | **+3.1 [+1.6, +4.6]** (null control -0.3 [-0.8, +0.1]) |
| share really better, net of noise | 21% | 17% | 23% |
| class A (opponent's move will not hurt much), n=20 | +8.9 [+2.3, +16.9] | +7.4 [-1.3, +16.3] | **+13.0 [+5.3, +21.7]** |
| class B (save a Pokemon for later), n=106 | -1.2 [-4.7, +2.1] | -1.7 [-4.6, +1.1] | -0.5 [-3.7, +2.7] |
| A and B, n=24 | | +5.4 | +9.0 [+3.2, +15.7] |
| repeated Protect: best non-Protect - net | +5.9 [+4.4, +7.4], n=185 | +2.7 [+1.4, +4.0], n=303 | **+5.0 [+3.8, +6.3], n=319** (null +0.3 [-0.3, +0.8]) |

So the net's switching is too rare (the overnight net unlearned it) and its repeated Protects are a real mistake: about 3 and 5 points per affected position. The "weakened" conclusion of the earlier correction is withdrawn.

## 9. Verdict: is the long stage (a) run worth starting?

**Not as more of the same.** The inputs now match (95.4% / 96.9%), matching changed nothing in play, and the retrains are flat: held-out accuracy stops improving after the first 4-8 minutes (28.4% to 29.9% over 20 more minutes), and the win rate vs simple_heuristics is 20.1% / 20.8% / 21.7% with all paired differences including 0. A 10-hour run of the same recipe would add perhaps a point of imitation accuracy.

What limits it (evidence in this note):
1. **The target is human play at median rating 1150 (VGC-Bench) / 1356 (Reg M-D):** top-1 agreement tops out near 30% (the baseline of "most common choice" is 23-24%), because many human choices are one of several reasonable ones. Imitating them reproduces their mistakes: the net's repeated Protect (36-37% of Protects vs 7-14%) and partner attacks (3x the human rate) are not human habits; they are the net's own error where the human data gives little signal (rare events, no information about what failed).
2. **Imitation does not teach the consequences:** the playout test shows a better alternative exists in about a quarter of switch and repeated-Protect positions, +3 to +5 points on average. A value learned from outcomes, not from labels, is what fixes that: that is stage (b).
3. The data is not the limit: Reg M-D vs VGC-Bench changes preview and metagame match but not the win rate.

**Recommendation:** skip the long stage (a) run. If a better start for stage (b) is wanted anyway, use Net 2 (`vendor/pikapro/work/net2/stage_a.pt`) as the init. Two caveats for stage (b): (i) a net with `use_res` needs the last-move outcome, which comes from log lines; `train_doubles_b.py`'s VecEnv has no log lines and its loader does not read `args["res"]` yet, so stage (b) either needs text-channel rollouts (slower) or `--no-res` nets; (ii) stage (b) rules in section 6 of the 2026-12-29 note are unchanged. I did not start stage (b).

## 10. Commands, if the long run is wanted anyway (from the repo root; the user starts it)

Expected time: the trainer runs at about 17 steps/s (17,000 decisions/s); one pass over VGC-Bench (1.55 M train decisions) is about 90 s; loading takes about 60 s and about 31 GB of RAM. The validation plateaus after about 4 to 8 minutes, so the early stop (patience 4 evaluations of 4 minutes, learning rate halved after 2 and 3) will most likely end phase 1 after 40 to 70 minutes; phase 2 (Reg M-D) a similar time or less; the hard cap is `--budget-min 600`. Conversion is already done (`ds_v3`, `ds_md3_md`), so no `--md-replays` is needed.

Start (also resumes: the same command continues from `state.pt`):

    powershell -NoProfile -ExecutionPolicy Bypass -Command "$env:PIKAPRO_USAGE='vendor\pikapro\work\usage\doubles_md_usage.txt'; $env:OMP_NUM_THREADS='4'; vendor\pikapro\venv\Scripts\python.exe -X utf8 -u teamfinder\scripts\pikapro\human_train_a2.py --phase1 vendor\pikapro\work\human\ds_v3 --md-dir vendor\pikapro\work\human\ds_md3_md --out vendor\pikapro\work\stage_a2 --md-test"

Stop cleanly (the best checkpoint is kept):

    powershell -NoProfile -ExecutionPolicy Bypass -Command "New-Item -ItemType File -Force vendor\pikapro\work\stage_a2\STOP"

Delete that STOP file before resuming. Evaluate (per seed 777 to 781, matched view, then the paired report against Net 2):

    powershell -NoProfile -ExecutionPolicy Bypass -Command "$env:PIKAPRO_USAGE='vendor\pikapro\work\usage\doubles_md_usage.txt'; $env:DBL_REQUEST_VIEW='human'; vendor\pikapro\venv\Scripts\python.exe -X utf8 teamfinder\scripts\pikapro\dbl_seat_eval.py vendor\pikapro\work\stage_a2\stage_a.pt --view human --pairs 100 --games 8 --seed 777 --out vendor\pikapro\work\stage_a2_s777.json"

(about 15 s per seed; repeat for 778 to 781, average `per_pair`, and compare with `teamfinder/results/data/2026-12-30-parity/net2_5seeds.json` using `dbl_paired_report.py`).

## Files
`teamfinder/scripts/pikapro/`: new `human_audit_regmd.py`, `dbl_parity_groups.py`, `dbl_seat_eval.py`, `dbl_paired_report.py`, `human_partner_rate.py`, `dbl_target_audit.py`; changed `dbl_playout.py` (Seat bug, views, previous-action, results window), `dbl_switch_test.py` (same bug), `human_convert.py`, `human_build_dataset.py`, `dbl_net2.py` (`use_res`), `net2_runtime.py`, `human_train_a.py`, `human_train_a2.py`, `dbl_input_parity.py`, `net2_vs_heuristics.py` (`--out`).
