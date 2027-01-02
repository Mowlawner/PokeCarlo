# Real-winner prediction test: downloader, tooling, lost-belief fix, overnight command (2027-01-02)

The test's rules are in `2027-01-02-pikapro-real-winner-prediction-prereg.md` (committed before any result). Nothing below is a result of the test: the only games run were pipeline checks on already-downloaded, already-trained-on games (`vendor/pikapro/work/pred/pipe_*`), whose output I did not interpret.

## 1. Downloader (`human_download_regmd.py run`)
Lists Reg M-D Bo3 replays from now back to the start of the training listing (2026-12-29 16:23 UTC, about 275 listing requests, 18 min), groups them into candidate sets (same two players, at most 45 min apart), drops every candidate that contains a trained-on replay, keeps sets with at least one rated game (the listing shows a rating on one game per set), one set per player pair, at most 3 per player, and orders them: sets entirely after the training listing first (time-disjoint), older ones next, random inside each (seed 1). Target 3,400 candidate sets, about 8,200 replays, **one request per 4 s: about 9.5 h** (plus 18 min for the listing). Resumable (listing cursor, one file per set), STOP file, any prefix of the order is a valid random sample. The real set id is read from each log's "Game n of a best-of-3" line and the analysis regroups by it (a rematch can put one game of a neighbouring set in a group; that costs one request).
Expected usable yield: the pipeline check on top-rated trained-on games kept 29% after the rules (mostly the per-roster cap, because popular rosters repeat a lot); the new sets have the per-player cap already in the plan, so I expect about **1,000-2,000 analysed sets from 3,400 candidates**. That covers a moderate effect for the fast pilots (97%+ power) but not a weak one (63% at 3,000 sets, less at 1,500).

## 2. Tooling (all tested on the pipeline data)
`pred_sets.py` (regroup, filters, caps, orientation, sheet filling, engine check), `pred_baseline.py` (roster model trained on the 9,983 older games: held-out log-loss 0.6788 vs 0.6931 for a coin, accuracy 59.1%), `pred_run.py` (plain net and lookahead, both sides, sides swapped), `pred_bot.py` (our bot, both sides, challenger swapped), `pred_analyze.py` (logistic regression with rating control, cluster bootstrap over components of shared players/rosters, cross-fitted log-loss gain vs the baseline, PASS rule), `pred_power.py`, `overnight_pred.py` (driver). The open-sheet filling rule (32 points in the favoured attack stat, Speed 32/14/0 by nature, rest HP then Defence; nature from the sheet) is the same for every pilot. The real sheet in the logs carries the nature, so it is used.

## 3. Hidden state lost in 23% of decisions (ranking games) but 8% (vs our bot)
Method: 120 lab-matchup games with the lookahead on both sides, a dump at every belief death with the first failure of every particle. Findings (share of particle failures at death): hit points outside the tolerance 18%, move order differs 18% (hidden Speed), a forced or turn switch to a Pokémon that is not in the particle's bring 24%, a `pass` where the particle must move or switch 10%, others. Causes I found and fixed, and what did not matter:
- **A display-only difference**: the target shown for a spread move differs between Showdown and the engine; the log comparison now ignores it (it had been counted as a mismatch). (First attempt had an off-by-one and did nothing; fixed after the probe showed no change.)
- **Opponent's past switches are stored by species, not bench index**, so re-drawing the unseen Pokémon cannot change which Pokémon a past switch brought in (rejuvenation acceptance is 82%).
- **Recovery**: when the belief dies it is rebuilt from the public history (preview, leads, every update) with a 2.5x looser hit-point tolerance, at most twice; public inputs only.
- A broader spread prior (40% of draws are random legal spreads and natures; species missing from the pool no longer get an all-zero spread): no measurable effect on its own (75.4% alive either way).
Result on the same 120 lab games: belief alive at **89.3%** of decisions (was 75.4%), games with a dead belief 44 (was 87); it costs about 30% more time per game (381 s vs 268 s per 120 games), so the lookahead plan uses 1,200 games/h instead of 1,700. Vs `simple_heuristics` (50 pairs x 4 games): lookahead 62.0%, plain 44.5%, paired +17.5 [+8.5, +26.0] (before: +21.0 [+12.5, +29.0]; the intervals overlap, 200 games); belief alive 96.7% (was 94.6%). Showdown smoke test (48 games vs our bot): alive 98.7% (was 92.6%), 0 problems.
**Leak check rerun after the changes, from both sides: 40/40 identical with us as side 0 (37 searched, leak control identical in 5/40) and 40/40 with us as side 1 (37 searched, 4/40).** The Showdown path reads the opponent only through `open_sheet` (checked by `sheet_leak_check.py`).
What still kills beliefs: the remaining 11% of decisions, mostly hidden Speed (move order) and hit points with real human-like spreads; not attempted.

## 4. Overnight command (`overnight_pred.py`, at most 9 h, resumable)
Stages: sets -> baseline -> plain (60 games per set, all sets) -> bot (40 games per set, all sets) -> lookahead (12 games per set on as many sets as fit, same order; deadline 8 h 55 min after the first start). The lookahead sets are a prefix of the same random order. Quick test (40 pipeline sets, including a STOP during the bot stage and a resume, and a deadline check) passed; two bugs found and fixed by it (an old log line re-triggering the stop; a deadline mistaken for a stop). Expected plan: with 1,500 kept sets about 3.3 h for the fast pilots and 541 lookahead sets (5.4 h); with 1,000 kept, 650 lookahead sets; with 2,000, 431.

## Download finished; roster cap 3 vs 10 (2027-01-02, before any prediction result)
Downloaded 2,080 set files, 5,010 replays (1,999 sets after regrouping by the log's set id; 81 incomplete, 19 without 2 wins). Fixed on the way: `pred_sets.py` did not read the set id from the real log markup (`Game 3</strong> of <a ...>`), so every set was dropped; the earlier pipeline check used single games and never exercised it.

| roster cap | kept sets | rated both | "new" window | largest player+roster component | components |
| --- | --- | --- | --- | --- | --- |
| 3 | 914 | 877 | 344 | 409 (45%) | 210 |
| 10 | 1,265 | 1,218 | 506 | 1,090 (86%) | 116 |

(The player cap of 3 and the one-set-per-pair rule never bind.) Power on the real component structure (`pred_power_real.py`, cluster-robust SE, 877 rated sets for cap 3 vs 1,218 for cap 10, 0.2 correlation of z with the rating difference): cap 3 b_z=0.10: 0.41, b_z=0.25: 0.95; cap 10: 0.75 / 1.00. The cap-10 numbers are not trustworthy: with one cluster holding 86% of the sets the cluster-robust variance is badly underestimated and the bootstrap has effectively one big cluster.
**Decision by the amendment's rule: keep 3.** Rule (a) passes (+38% sets), (b) fails (largest component 86%, limit 10%), so (c) is not used. **Problem found in the original design:** even with cap 3 the player+roster grouping already gives a 45% component (linking by player alone: largest 2%; by roster alone: 4%), so the pre-registered cluster bootstrap is weaker than the design-effect 1.15 assumed. Not changed (the grouping is the user's instruction); options are in the chat summary. Lookahead coverage with cap 3: 669 sets (640 rated), 12 games per set; estimated total 8.99 h. Default `--roster-cap` is 3.

## Amendment 2 implemented: official CI, coverage check, power (2027-01-02, fake outcomes only, no real result exists)
Code: `pred_ci.py` (player bootstrap, roster bootstrap, dyadic sandwich with PSD-projected sharing matrix, official = widest), `pred_analyze.py` now uses it for b_z, the cross-fitted gain and the pilot-minus-baseline difference and reports all three each time (`b_z_cis`, `crossfit_gain_cis`, `gain_minus_baseline.cis`); folds are by player cluster. Cap-3 list (877 rated sets): 450 player clusters (largest 14), 399 roster clusters (largest 33). `pred_coverage.py` runs the fake-outcome check and the power.

**Coverage on fake outcomes** (real cap-3 rated sets, winners from rating + roster and player effects, SD 0.3, plus a fake pilot feature as clustered as a real one but with no effect; 1,000 data sets, 500 bootstrap replicates; required >= 93%):

| statistic (true value 0) | player | roster | dyadic | **official** (Wilson) |
| --- | --- | --- | --- | --- |
| b_z | 93.9% | 93.9% | 96.0% | **96.1%** [94.7, 97.1] |
| paired gain difference, two fake features | 95.9% | 95.7% | 96.3% | **96.6%** [95.3, 97.6] |

Passed, so nothing else was changed. The two bootstrap CIs alone sit just under 95%, the dyadic one is a little conservative, the widest of the three is at 96%.

**Power with the official CI** (same simulation, true b_z in the outcome; 500 data sets each; share whose official lower end is above 0):

| sample | b_z = 0.10 (weak) | b_z = 0.25 (moderate) |
| --- | --- | --- |
| all 877 rated sets (plain net, our bot, roster baseline) | 19% [16, 23] | 89% [86, 92] |
| the 641 rated sets of the first 669 kept (lookahead) | 16% [13, 20] | 76% [72, 80] |

(The older i.i.d. simulation, `pred_power.py`, promised 63% for weak and 87-97% for moderate effects at 3,000+ sets; that is superseded, because the cap leaves only 914 sets and the CI is now wider.) **A failed test therefore rules out only effects we had good power to detect: a moderate effect (b_z about 0.25, odds x1.28 per SD) for the plain net and our bot, a somewhat larger one for the lookahead; a weak effect (b_z 0.10) would usually be missed by every pilot.** The lookahead's 12 games per set also attenuate its measured effect.

**Parser test** (`tests/test_pred_sets_parser.py`, real best-of-three in `tests/data/bo3_real_set.json`, 3 logs of one set): set id and game number are read, the set is regrouped (also when its games sit in different files), filtered and oriented. With the old regex 3 of the 4 tests fail. The set-id bug was invisible before because the earlier pipeline check used one-game "sets".
**Report step on fake data:** `overnight_pred.py report` on fake results for the real cap-3 list ran in 32 s and printed all three CIs per pilot (no conclusion drawn).
