# Doubles pilot: Arm C (rich inputs + augmentation) verdict, fair comparison, bridge, vs our bot, habits, next step (2026-12-28)

Branch `feature/pikapro-richer-inputs`. Final-test teams never loaded; no new training run started (only the checks below and two sub-10-minute trainer tests of the new stop rules). Data and printed outputs: `results/data/2026-12-28/`.
Arm C = rich inputs (6,819 values) + Arm B's per-game shuffling and member swaps, 2 training hours, same seed/settings as A and B.

## 1. Verdict by the pre-registered rule: **FAIL (one clause, by 0.010)**

`dbl_rich_report.py` (committed, unchanged) prints, unseen = 100 hourly pairs vs simple_heuristics, 20 games per orientation per pair; train = 100 train pairs:

| check (train min) | B unseen | C unseen | B train | C train |
|---|---|---|---|---|
| 1 (20) | 28.6 | 23.6 | 26.1 | 23.5 |
| 2 (40) | 31.4 | 27.8 | 31.3 | 29.4 |
| 3 (60) | 33.0 | 32.1 | 34.1 | 32.0 |
| 4 (80) | 35.0 | 35.3 | 35.3 | 33.8 |
| 5 (100) | 33.1 | 37.5 | 33.8 | 36.9 |
| 6 (120) | 32.4 | 37.8 | 36.8 | 37.9 |

Rule 1 **pass**: C - B (mean of last 3 checks) = **+3.4 points [+1.5, +5.2]** (needs >= +3.0 and CI lower end > 0). C's slope over its last 4 checks +1.94 points per check.
Rule 2 **pass**: layout test of C, train teams exact 38.3 -> members reordered 35.8 (drop 2.4) and moves reordered 35.3 (drop 3.0); both <= 5. (Not part of the rule, worth knowing: on UNSEEN teams exact 39.2 -> members reordered 34.6, a 4.6-point drop, close to the limit; B showed none.)
Rule 3 **fail**: entropy 1.88 -> 1.48 (ok, >= 0.5), losses finite, but the mean value loss of the last 10 logged updates is 0.556, not below the 0.546 of the first 10 stage-2 updates (the middle of stage 2 was 0.543). Value loss is flat within about 0.01 over the whole run; this clause was meant to catch a value head that does not learn, and the data cannot tell a learning value head from a flat one at this resolution. The rule stays as written: FAIL. Rule 4 (preconditions: cargo tests, hidden-information tests, parity) held, see the previous note.
Training health, last 10 logged updates: entropy 1.48, KL +0.0024, clip fraction 0.009 (clip fraction fell from 0.09 as the learning rate decayed).

## 2. Fair comparison: equal training games

Games: A 9.95 M, B 8.77 M, **C 3.97 M** (C is ~2.2x slower per hour). `dbl_rich_equal_games.py` interpolates each arm's 100 pair-rates in games between its checks (never extrapolating).

| unseen vs simple_heuristics | A | B | C |
|---|---|---|---|
| at about 4 M games (C's last check) | 37.1 (A's check at 4.0 M) | ~32 (between its 3.5 M and 4.8 M checks) | 37.8 |

- **C - B at equal games: +6.2 points [+3.9, +8.4]** (C's last 2 checks vs B interpolated at the same games), +5.9 [+3.8, +8.0] using the last 3.
- **C - A at equal games: +1.3 [-1.2, +3.9]** (last 2), +1.2 [-1.2, +3.5] (last 3): level with A, not shown better.
- **Was C still improving?** Yes on this metric: unseen slope **+1.94 points per check [+1.08, +2.81]** over its last 4 checks (+1.25 [+0.07, +2.42] over the last 3), while the learning rate was already decaying toward 10%. A's slope over its last 4 checks was -0.20 [-1.07, +0.65] and B's -0.36 [-1.24, +0.56]: both had stopped by then. A's train-minus-unseen gap was 15.8, C's is -0.6, so C's gains are not memorised team layouts.

## 3. Bridge: does the rich net play the same through dbl_bridge_net.py as in the engine?

- **Inputs and actions: yes.** `obs_parity_rich.py` with the C checkpoint over 1,000 games / 27,113 decisions: the net's greedy action from the Showdown-text observation differs from the one from the training-env observation in 3 decisions, **all 3 on decisions whose observation differs** (the same 6 pre-existing mismatches as the basic encoder); **0 differing actions where the observations are equal**. Through the live bridge (2,400 games) 21,039 decisions had 0 shape errors, 0 non-finite inputs, 0 empty masks, 0 illegal choices.
- **Win rate: lower through Showdown, for every net.** C vs simple_heuristics on the 100 unseen pairs: bridge 35.6% (2,400 games) vs engine 40.7% (2,000), **-5.1 [-8.3, -1.9]** (per-pair paired). The control, Arm B's basic-input net: bridge 28.4% vs engine 32.4%, **-4.0 [-7.4, -0.7]**; Arm A earlier -2.5 [-5.8, +0.6]. All three are in the same range (-2.5 to -5.1) and the differences between nets are inside the noise, so this is an offset between the pikapro engine plus its in-engine opponent and a real Showdown server, not something the rich encoder introduces and not a bridge input/action fault. I found nothing in the bridge to fix; I did not locate the source of the offset (candidates: engine-vs-Showdown rule differences, the heuristic opponent running as a Showdown client). It matters for reading engine numbers (training checks are ~4 points optimistic vs Showdown) but not for the vs-our-bot comparison below, which runs everything through Showdown. One bridge run crashed in a timeout path (killing an already-exited process) under CPU load; fixed in `dbl_diag_bridge.py` (try/except) and that run was redone in full.

## 4. Against our bot (800 games on the same 100 unseen pairs, 95% CIs resampling pairs; plus 800 games on the 100 training pairs)

| | A (no fix) | B (augmentation) | C (rich + augmentation) |
|---|---|---|---|
| unseen pairs | **22.5 [18.6, 26.6]** | 12.5 [10.1, 15.1] | **19.0 [15.6, 22.5]** |
| training pairs | 36.0 [31.5, 40.5] | 16.9 [13.0, 20.9] | 24.6 [20.5, 28.7] |

Paired differences, unseen: **C - B +6.5 [+2.9, +10.2]**, **C - A -3.5 [-8.1, +1.0]**. Training pairs: C - B +7.8 [+3.0, +12.5], C - A **-11.4 [-16.2, -6.5]**. C beats B clearly; it does **not** beat A against our bot (unseen: not significantly below; train: significantly below, but A's training-team score is mostly the memorised layout, 36.0 vs its 22.5 unseen). No job failed in any of the six runs; the net's bot-side errors were not looked at again.

## 5. Habits, C vs B (and A), 800 games each vs our bot, bootstrap over games (`dbl_rich_habits.py`)

| per game | A | B | C | C - B |
|---|---|---|---|---|
| voluntary switches (our bot: 0.69) | 0.001 | 0.000 | 0.001 | +0.001 [0.000, +0.004] |
| moves into an immune target | 0.515 | 0.445 | 0.477 | +0.032 [-0.066, +0.136] |
| (per 100 moves) | 5.04 | 4.78 | 5.04 | |
| failed Protects | 0.422 | 0.435 | **0.330** | **-0.105 [-0.186, -0.025]** |
| Protects that blocked nothing | 0.296 | 0.320 | 0.378 | +0.057 [-0.004, +0.117] |
| moves into a Protected target | 1.589 | 1.315 | 1.400 | +0.085 [-0.086, +0.251] |
| Mega Evolved (share of games) | 0.855 | 0.904 | 0.929 | +0.025 [-0.001, +0.052] |
| brings exactly slots 0-3 (share) | 0.228 | 0.320 | 0.231 | **-0.089 [-0.133, -0.045]** |

Brought-slot frequency (slots 0..5; members are listed alphabetically, uniform choice of 4 would be 0.67 each): A 0.77 0.89 0.76 0.55 0.51 0.42; B 0.82 0.78 0.76 0.77 0.34 0.46; **C 0.78 0.82 0.59 0.79 0.43 0.49** (max-min 0.39 vs 0.47 for A and B). So the rich inputs reduced consecutive-Protect failures (0.33 vs 0.43 per game) and the "always the first four" bring habit; they did **not** fix voluntary switching (still about 0: the net practically never switches), nor immune-target moves (5 per 100 moves, unchanged). The slot bias in the bring is reduced, not gone.

## 6. Recommendation: one overnight run, with a hard gate at hour 4

Against your two conditions: **(a) C above A against our bot: no** (19.0 vs 22.5 unseen, CI of the difference includes 0; -11.4 on training teams). **(b) Clearly still climbing: yes on the training-time metric** (+1.94 points per check [+1.08, +2.81] with the learning rate already decaying; level with A at equal games, and 4.0 M games against A's 10 M and B's 8.8 M), with no train/unseen gap. What is **not** shown is that the climb carries to our bot: C has a single vs-bot measurement, and C's vs-bot score is lower than A's at the same heuristics score (37.8 vs 37.0 on heuristics, 19.0 vs 22.5 on the bot), so the two metrics are not interchangeable. That is the main risk. A fix instead of a run is not supported by the evidence: the one habit the inputs did not touch (no voluntary switching) would need a reward or action-space change whose effect I cannot predict from these data, and stopping self-play is not supported either, since the only arm without an overfit gap is still rising.

So: run C's recipe for 8 hours with fresh weights, **bot checks every 30 training minutes** (400 games each, so the one number that decides is measured as it trains), and kill it at hour 4 if it is not on track. Prepared, not started:

`teamfinder/scripts/pikapro/run_rich_overnight.ps1`: rich inputs, `--augment`, fresh weights in a new directory `vendor\pikapro\work\rich_overnight`, `--hours 8` (the cosine learning-rate schedule from 3e-4 to 10% runs over the whole 8 hours), checks every 30 training minutes, with stop rules: **PLATEAU** (from check 10, training hour 5: 3-check mean of unseen vs simple_heuristics up < 1 point over the previous 3, twice in a row), **COLLAPSE** (mean entropy of the last 10 logged updates < 0.4; C ended at 1.48), non-finite loss, the 8-hour cap. Both new stop rules were exercised for real in short trainer runs (a PLATEAU stop and a COLLAPSE stop, each wrote its reason to `STOPPED.txt`); the trainer's default behaviour is unchanged (`--plateau-metric bot`, `--plateau-from 6`, `--min-entropy 0`).
- **Manual gate, hour 4** (check 8): if the 3-check mean vs our bot (checks 6-8) is below 18% **and** the 3-check mean vs heuristics (unseen) below 38%, create `vendor\pikapro\work\rich_overnight\STOP` (it is on track to end below A).
- **Success** (judged after the run, not before): final net vs our bot on the same 800 unseen-pair games with a paired CI of (net - A's 22.5%) whose lower end is above 0, i.e. roughly >= 27%. Anything else is "no better than A", and then self-play on this recipe is not worth more hours.
- Cost: about 8.5 h wall, at C's rate roughly 6,000 updates (about 16 M games). Expect ~4-5 GB host memory.

Command (run from `C:\Users\elias\PycharmProjects\PokeCarlo-rich`; port 8000 must be free, the trainer starts and stops its own Showdown server):

```
powershell -NoProfile -ExecutionPolicy Bypass -File .\teamfinder\scripts\pikapro\run_rich_overnight.ps1
```
