# Doubles pilot: why it stalled (diagnosis, 2026-12-27) and the short test

Branch `feature/pikapro-trial`. The 12-hour doubles run stopped by the plateau rule after 10 training hours (14,551 updates, 43.05 M games). This note diagnoses it
without resuming it and without touching the final-test teams: only the 100 hourly (unseen) pairs and the 200-pair train set were played; the final split was
never loaded for play and nothing was selected on it. Data: `results/data/2026-12-27/`. Scripts: `teamfinder/scripts/pikapro/dbl_diag_*.py`.
Everything below is the final EMA net (`final_ema.pt`, identical weights to check 10) unless said otherwise. CIs resample team PAIRS (10,000 draws, seed 9001).

## Verdict in one paragraph

The net does not generalise because it has learned **how the training teams are laid out**, not how to play from what is on the field. Reordering the six members
of the *same* training teams drops it from 60.0% to 31.6% against the same opponent; reordering each set's four moves drops it to 28.5%. Every pool team (train,
hourly, final) lists its members alphabetically and nearly every set lists its moves alphabetically (members 100%, moves 99.6-100%), so slot position is a perfect team
fingerprint in training. The 21-point train/unseen gap, the flat unseen curve from hour 1, and the closer-to-training-is-better pattern all fit that. The test, the
bridge and the training loop are sound. The single fix tested next is team augmentation (swap 1-2 members for proven sets of other train teams, shuffle members
and moves each game). A second, independent limit is real but not testable in 2 hours: the observation has no species, item, ability, stat or speed (section 4).

## 1. Full curve (10 checks, 100 unseen pairs; vs our bot 4 games per pair, vs simple_heuristics 20 games per pair)

| check | train h | vs our bot, unseen | vs heuristics, unseen | vs heuristics, train pairs |
|---|---|---|---|---|
| 1 | 1 | 19.2 [14.8, 23.8] | 38.4 [35.2, 41.6] | 48.5 [45.2, 51.9] |
| 2 | 2 | 24.0 [19.5, 28.7] | 39.3 [36.2, 42.3] | 54.4 [50.8, 57.7] |
| 3 | 3 | 17.5 [13.2, 22.0] | 37.8 [34.6, 41.0] | 56.9 [53.8, 60.0] |
| 4 | 4 | 21.0 [16.5, 26.0] | 40.9 [37.5, 44.4] | 56.1 [53.1, 59.0] |
| 5 | 5 | 22.8 [18.0, 27.8] | 38.8 [35.6, 42.1] | 60.7 [57.2, 64.0] |
| 6 | 6 | 22.8 [18.5, 27.3] | 38.4 [35.1, 41.7] | 60.8 [57.5, 64.1] |
| 7 | 7 | 21.5 [16.8, 26.5] | 38.5 [35.3, 41.7] | 59.9 [56.7, 63.0] |
| 8 | 8 | 22.0 [17.5, 26.5] | 38.8 [35.4, 42.2] | 58.5 [55.2, 61.8] |
| 9 | 9 | 21.5 [17.0, 26.2] | 37.5 [34.3, 40.5] | 60.9 [57.7, 64.1] |
| 10 | 10 | 24.0 [19.2, 29.0] | 39.3 [36.2, 42.3] | 60.4 [57.1, 63.9] |

3-check averages (sliding): vs our bot 20.2, 20.8, 20.4, 22.2, 22.3, 22.1, 21.7, 22.5; vs heuristics unseen 38.5, 39.3, 39.2, 39.4, 38.6, 38.6, 38.2, 38.5;
vs heuristics train pairs 53.3, 55.8, 57.9, 59.2, 60.4, 59.7, 59.8, 60.0. (CIs in `curve.json`.)

Changes bigger than the noise (paired by pair): **only one**: train pairs vs heuristics, +6.7 [+4.7, +8.8] from checks 1-3 to 8-10, and all of it happened by hour 5
(5-7 to 8-10: -0.5 [-2.5, +1.5]). Unseen vs heuristics: checks 1-3 to 8-10 is -0.0 [-2.3, +2.2], slope from check 2 to 10 is -0.09 [-0.45, +0.26] points per check.
Unseen vs our bot: +2.2 [-1.2, +5.6], slope +0.21 [-0.36, +0.78]. Single-check noise (sd of check means) is about 1 point vs heuristics and 2 points vs our bot.
The plateau rule fired as written (8-10 vs 5-7 = +0.2 and 7-9 vs 4-6 = -0.5, both under 1 point).

## 2. Is the test right? Yes.

- **Checks 2 and 10 (39.3% both) are a coincidence.** Each of the 10 checks re-run from its saved `eval_NN.pt` and original seed reproduces the logged hourly and
  train means to float rounding, and the checkpoint `update` field matches the log. Weights differ every time (relative distance to the previous check 0.74, 0.46,
  0.34, 0.28, 0.23, 0.18, 0.15, 0.11, 0.08). Under one shared seed (777) check 2 gives 38.8% and check 10 gives 36.9%; only 70.1% of the individual games have the
  same outcome and the per-pair correlation is 0.56. The same net under two seeds gives 36.9% and 37.8%, so the test's own noise is about 1 point.
- **Bridge vs engine, same net, same opponent, same 100 pairs.** pikapro's own `simple_heuristics` can play through Showdown (`SessionHandler` takes built-ins), so I ran
  the net against it over the bridge: 2,400 games, 36.7% vs 39.3% in the engine (2,000 games). Paired difference -2.5 points [-5.8, +0.6]: no evidence of a
  transport problem, but a small one cannot be excluded. 0 invalid, 0 unavailable, 0 fallbacks, 0 unfinished, 0 failed jobs. (The first 1,200 games alone gave
  -3.6 [-6.9, -0.3]; the second 1,200 did not repeat it.) Mean game length through the bridge 6.0 turns. Earlier: 1,000/1,000 engine-vs-Showdown winner parity and
  0.02% observation mismatches (protocol).
- No bug found, nothing rerun beyond the above. One thing not investigated: checks 4 and 7 logged 1,218 and 8,498 in-game bot error messages from 2 and 4 jobs (all
  games finished and are counted); the other checks have 0-3.

## 3. Where it loses (final net; 100 pairs, 2 games per direction and orientation = 800 games per row)

| set | vs our bot | vs simple_heuristics |
|---|---|---|
| training teams, greedy | **41.2%** (330/800) [36, 46] | 60.5% [57, 64] |
| training teams, sampled | 41.2% (330/800) [37, 45] | |
| unseen teams, greedy | **20.8%** (166/800) [17, 25] | 39.2% [36, 42] |
| unseen teams, sampled | 21.2% (170/800) [18, 25] | |

- **The train/unseen gap is 20 points against our bot and 21 against the heuristics.** Even on training teams the net does not beat our bot (41.2%), so
  memorisation is not the only limit.
- **Greedy vs sampled makes no difference** (41.2 vs 41.2, 20.8 vs 21.2). Per-pair results are not identical (correlation 0.56-0.68), so the sampling was active.
- **Archetype of the net's team** (first match of Trick Room > weather/terrain setters > Tailwind > redirect/support > other; the pool is 36% Trick Room). On
  unseen teams vs heuristics: Tailwind 47.7%, weather/terrain 44.1%, Trick Room 35.0%, redirect/support 34.4% (3 teams); vs our bot (ten checks pooled, 4,000 games):
  Tailwind 30.8%, weather/terrain 24.8%, Trick Room 19.0%, redirect/support 6.1% (3 teams, 180 games). **On training teams the archetypes are equal** (59.7-64.5%
  vs heuristics, 38-45% vs our bot), so the archetype differences appear only where the net has not memorised the team. Only 1 unseen team is "other"; per-bucket
  CIs are wide (`split-archetype-closeness.json`).
- **Closeness to the training set** (each unseen team's max shared species with any train team; by construction at most 4: 1 team shares 2, 15 share 3, 52 share 4).
  Teams sharing 3 species do worse than teams sharing 4 in every dataset: heuristics 32.8% [26, 39] vs 41.6% [37, 46]; our bot R3 13.8% [7, 21] vs 23.2% [18, 28]; R2 14.9%
  vs 23.3%; ten checks pooled 15.4% [10, 21] vs 23.7% [21, 27]. A second measure, how many of a team's six complete sets also occur in a train team, is **not** monotone
  (vs our bot R3: 22.9 / 19.4 / 22.3 for 0 / 1-2 / 3+ sets; heuristics 30.4 / 39.6 / 41.8; pooled 17.7 / 20.5 / 24.9), so I only claim the species result.

## 4. What the net sees

pikapro's `basic` observation (1,688 floats, documented in `vendor/pikapro/repo/docs/python/encoders.md`, column names checked in the installed build) has **no ids at all**
and few features. Per Pokémon row (12 rows: own six, foe six): present, active, fainted, HP fraction, six status flags, seven boost stages, 18 type flags, the Mega/gimmick
flag, then four move slots of (known, base power/200, 18 type flags, physical/special/status, PP fraction, disabled). Per side: team size, fainted count, gimmick used,
side conditions. Field: weather, terrain, Trick Room, Gravity, Magic/Wonder Room, turn, request kind.

So the net gets types and move power/type/category, **not** the things I had asked about as "IDs". What is missing, and what it costs:
- **Species, item, ability, nature, stats, level.** No speed (turn order is invisible except through speed boosts and paralysis), no HP numbers, no Intimidate/Levitate/Defiant,
  no Focus Sash/Choice lock/Life Orb, no knowledge of which stone makes a Mega possible.
- **Move effects.** Protect, Detect, Swords Dance and Trick Room-like moves are all "status" with a type; priority (Fake Out, Sucker Punch), targeting (spread, ally),
  Protect's consecutive-use failure and recoil are not encoded. The log shows consecutive-Protect failures (below).
- **Derived numbers.** No damage estimate, no type-effectiveness of each move into each target, no KO threat, no speed comparison.
- **History.** No last move, no Protect counter, nothing about what the opponent used last turn beyond revealed move slots.
- Foe unknowns are zeros, not "unknown" flags other than `known`.

Consequence: the net can only recognise *which team it is playing* from the combination of types, move powers and slot order, and then replay what worked. A richer
encoder (Rust, or Python `embed_all`, which costs Python per battle per step) is the other big lever; it was not tested (no 2-hour version exists).

## 5. Training health

Source: `train.log` (decoded from UTF-16), `health.json` (rollouts of the final live net against itself on train teams, 13,230 decisions).
- **LR schedule as designed:** cosine from 3e-4; 2.95e-4 at 1 h, 2.30e-4 at 4 h, 1.62e-4 at 6 h, 9.5e-5 at 8 h, 4.8e-5 at 10 h (16% of the start, because the run stopped at
  10 of its 12-hour decay span, so the learning rate never reached its floor).
- **Entropy:** 0.51 nats per decision against a mean log(#legal choices) of 3.57 (ratio 0.15). Mean top-1 probability 0.82; 89% of decisions have a top choice above 0.5.
  Peaked but not collapsed (entropy bonus 0.01). The log never printed entropy, value loss or KL (only the PPO loss), so these come from the rollout.
- **Value:** MSE 0.60 against a return variance of 0.95: explained variance 0.37. Reward `ko`.
- **KL(final live || older live checkpoint):** 0.14 (150 updates earlier), 0.25 (550), 0.55 (2,550), 0.82 (4,550), 1.91 (9,550), 3.15 (12,550), 3.45 (13,550); KL to the EMA 0.10.
  The policy kept moving a lot per 100 updates at the end although the checks were flat.
- **Self-play stayed balanced:** seat 0 vs the live net 0.50 throughout; vs older checkpoints 0.57 (1 h) to 0.58 (10 h); vs junk-piloting heuristics 0.958 to 0.976.
- **Size:** MLP 1688-512-512 with a 2,569-way policy head, about 2.4 M parameters. A size comparison was not run, so "too small" and "too big" are both untested.
- **Final EMA vs its own older EMAs** (greedy both, 100 pairs, 20 games each, final wins):

| opponent | train pairs | unseen pairs |
|---|---|---|
| stage-1 net (15 min) | 78.3 [74.5, 82.0] | 60.5 [55.7, 65.3] |
| check 1 (1 h) | 68.4 [64.0, 72.9] | 51.8 [47.0, 56.5] |
| check 2 (2 h) | 63.6 [59.2, 68.0] | 52.4 [48.4, 56.4] |
| check 3 (3 h) | 57.9 [53.8, 62.0] | 50.4 [46.1, 54.9] |
| check 5 (5 h) | 54.0 [50.1, 58.0] | 47.6 [43.4, 51.9] |
| check 7 (7 h) | 51.8 [47.7, 55.9] | 49.6 [45.8, 53.5] |
| check 9 (9 h) | 49.1 [46.1, 52.0] | 50.4 [47.4, 53.4] |

  On training teams the final net beats the older ones in proportion to their age up to about hour 7. **On unseen teams it is level with every checkpoint from hour 1 on**; its only
  edge there is over the stage-1 net. Stage 1 vs heuristics: unseen 29.3%, train 37.0%, so stage 2 added 9 points on unseen (by hour 1) and 24 on train (by hour 5).

## 6. Replays and mistakes (net vs our bot, unseen teams, greedy, 800 games)

`results/data/2026-12-27/replays/`: 5 losses and 2 wins picked at random (seed 9301) from those 800 games (634 lost, 166 won), as `.log` and `.html` (the `.html` loads
Showdown's replay viewer from the internet) plus `index.md`. Counts below are mechanical, from the logs (`logs_R3_unseen.json`, `logs_R1_train.json`), per game, net vs our bot:

| per game (unseen teams) | net | our bot |
|---|---|---|
| turns | 7.0 | 7.0 |
| **voluntary switches** | **0.001** | **0.65** |
| moves into **immunity** | 0.47 | 0.16 |
| Protect uses | 1.49 | 1.54 |
| consecutive-Protect **failures** | 0.42 (28% of its Protects) | 0.14 (9%) |
| Protects that blocked nothing | 0.25 | 0.34 |
| moves into a Protected target | 1.41 | 1.06 |
| damaging move that hit its own ally (targeted / spread) | 0.00 / 0.05 | 0.00 / 0.02 |
| KOs scored (lost games) | 1.1 | 4.0 |
| first KO scored (lost games) | 12% | 88% |

- **Switching:** the net almost never switches voluntarily (0.001 per game on unseen teams, 0.016 on training teams); our bot switches 0.65 times a game.
- **Protect:** on unseen teams the net uses Protect twice as often as on training teams (1.49 vs 0.71 per game) and fails it consecutively far more (0.42 vs 0.15): a default
  action when the situation is unfamiliar. The net cannot see a Protect counter.
- **Targeting:** 3x as many moves into immunities as the bot; ally hits are rare. About 1.4 attacks a game go into a Protected target (the bot 1.1).
- **Team preview:** the bring is position-biased. Net: slot 1 (first alphabetically) 0.75, slot 2 0.87, then 0.70, 0.62, 0.53, 0.45 on unseen teams (0.81, 0.81, 0.71, 0.64, 0.48, 0.39
  on training teams); our bot 0.47-0.68, flat. The net brings a Mega holder in 88% of games (93% on training teams) and never fails to Mega when it brought one (0.5%).
- **Mega timing:** the net Mega Evolves on turn 1 in 69% of its Mega games (bot 84%) and on turn 5 or later in 7% (bot 6%); no sign of a Mega problem beyond that.
- **Lost games are decided early:** the bot scores the first KO in 88% of the net's losses. Reading the replays: e.g. `1212399` (4 turns, 0-4) the net led Garchomp and Delphox into
  Kingambit and Salamence, Mega Delphox was one-shot by a Sucker Punch on turn 1 and the leads then traded badly; a lead/bring decision, not a rules error.
- No invalid or unavailable choices anywhere.

## 7. The single most likely cause and the short test

**Cause: the net keys its play on the exact layout of the training teams (member order, move order), i.e. it memorises teams instead of reading the position.**
Evidence, strongest first:
1. **Layout test** (`perturb.json`; final net vs simple_heuristics, 100 pairs, 2,000 games per row, both orientations):

| teams | net win rate |
|---|---|
| training teams, exact | 60.0 [56.5, 63.5] |
| same teams, members reordered | **31.6** [28.4, 34.9] |
| same teams, each set's moves reordered | **28.5** [25.4, 31.7] |
| 1 member swapped for a proven set of another train team, order shuffled | 26.4 [23.5, 29.4] |
| 2 members swapped | 24.1 [21.3, 26.9] |
| unseen teams, exact | 36.2 [33.1, 39.3] |
| unseen teams, members reordered | 30.1 [27.1, 33.1] |

   Nothing about the teams' strength changes when the order does, yet the net loses 28-31 points. All pool teams are alphabetical (members 100%, moves 99.6-100%), so in training
   a slot index meant a specific species and move.
2. The gap opens early and never closes: unseen flat at 38-39% from hour 1 while train pairs rise 48 to 60; the final net beats its hour-1 self 68% on train and 52% on unseen.
3. Closer to the training teams is better (section 3) and the archetype differences exist only on unseen teams.
4. No sign of the alternatives: a wrong test or bridge (section 2), an unstable or collapsed policy (section 5), greedy vs sampled play (section 3). "No sign" is not proof: network size and the reward were not varied.

What is **not** shown: that fixing it gets the net past our bot. Even on training teams it is at 41%, and the observation lacks speed, items, abilities and move effects. The
test below only asks whether the generalisation gap is a layout/memorisation problem.

### The test: two arms, 2 training hours each, same seed and settings except the fix
- **Arm A (control):** exactly the 12-hour run's settings (`--hours 2` so the learning-rate decay spans the arm), seed 5,100,000, checks every 20 minutes without bot games.
- **Arm B (the fix):** `--augment`: every proven team in play (the learner's and, in stage 2, the opponent's) is a variant of a train team: 20% keep all six members, 80% have 1 or 2
  members swapped for complete proven sets from other train teams (species and item clauses kept, pikapro validates: 49,918 of 50,000 accepted in the smoke test); then the six members
  and each set's four moves are shuffled. A pool of 200,000 variants is built at start. Donors are train teams only; hourly and final teams never enter. The "train pairs" check
  stays on the original train teams and the unseen check on the original hourly teams.
- **Optional arm C** (only if B passes): `--aug-keep 1.0`, shuffle only, nothing swapped, to see which half of the fix matters. **Optional arm A2:** a second control with seed 5,200,000 to measure run-to-run noise.
- Time: about 2 h 10 min wall per arm (6 checks of about 1 minute each), about 4 h 20 min for A then B.

**Pass rule, fixed before any arm has run.** Unseen pairs = the 100 hourly pairs. Metric = net vs simple_heuristics (4,000 games per check), the mean of the last three checks (training minutes 80, 100, 120).
- **PASS:** B - A >= **+4.0 points** and the paired 95% CI (resampling the 100 pairs) has its lower end above 0. (The 10-hour run's unseen rate between 3-check averages moved 0.0 [-2.3, +2.2], so 4 is outside that noise.)
- **PROMISING (not a pass):** the CI lower end is above 0 but B - A < +4, or B's unseen rate over its last four checks rises by >= 1.0 point per check: justifies one longer B run only.
- **INCONCLUSIVE:** A2 was run and |A2 - A| >= 3 points.
- **FAIL:** anything else; the fix does not help within 2 hours.
- Reported with the verdict, not part of it: the train-minus-unseen gap per arm; each arm's final net vs our bot on the 100 unseen pairs (800 games); the layout test on each arm's final net (B should lose
  far less when the order is shuffled). A bot result of B below A by more than 3 points would be reported as "mixed" even with a PASS.
- Caveats set in advance: one run per arm (seed noise is only measured if A2 is run); B starts by being worse on the exact alphabetical layout than a net that has memorised it, and 2 hours may be too short for it to show gains
  (the PROMISING tier covers that); the observation limits in section 4 stay in both arms.

### Commands (repo root `C:\Users\elias\PycharmProjects\PokeCarlo`)

Run both arms one after the other (A then B):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\teamfinder\scripts\pikapro\run_short_test.ps1 -Arm AB
```

or one at a time with `-Arm A` and `-Arm B` (optional `-Arm C`, `-Arm A2`). Stop an arm by creating `vendor\pikapro\work\short_<arm>\STOP`; the same command resumes it.
When both are done, the verdict:

```powershell
vendor\pikapro\venv\Scripts\python.exe -I teamfinder\scripts\pikapro\dbl_short_report.py
```

The secondary checks (vs our bot on each final EMA, and the layout test on each) are run afterwards with a Showdown server; I run them when you tell me the arms have finished:

```powershell
vendor\pikapro\venv\Scripts\python.exe -I -u teamfinder\scripts\pikapro\dbl_diag_perturb.py vendor\pikapro\work\short_A\final_ema.pt vendor\pikapro\work\short_A\perturb_final.json 10
```

```powershell
teamfinder\.venv\Scripts\python.exe -u teamfinder\scripts\pikapro\dbl_eval.py --checkpoint vendor\pikapro\work\short_A\final_ema.pt --pair-set hourly --pairs 100 --games 2 --jobs 8 --out vendor\pikapro\work\short_A\bot_final.json
```

(the same two with `short_B`).

### Smoke test of arm B
`--check-only --augment`: seat-0 teams all proven train variants in stage 1 and stage 2 (1,835 distinct among 1,874 stage-1 episodes), junk only as the opponent in stage 1. A 5-minute run with
the forced stage switch and two checks worked (49,918 of 50,000 variants accepted; checks write per-pair rates, which the report reads). Default behaviour of `train_doubles.py` is unchanged
(`--augment` is off by default; the only other change is the per-pair rates saved in each check's json).

## Changes to code in this task
`dbl_bridge_net.py`: opt-in `DBL_SAMPLE=1` (sampled instead of argmax play; default unchanged) and the mode recorded in the diag. `train_doubles.py`: `--augment`, `--aug-pool`, `--aug-keep`,
`--aug-swap`, per-pair rates in each check. New: `dbl_augment.py`, `dbl_diag_*.py`, `dbl_short_report.py`, `run_short_test.ps1`. No driver, system or default setting was changed. The Showdown server I started for this was stopped (PID 95376).
