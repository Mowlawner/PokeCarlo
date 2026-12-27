# Pikapro doubles pilot (Reg M-D VGC, two-stage curriculum): feasibility and protocol (committed before any training)

Branch `feature/pikapro-trial`. Pikapro stays a training tool only: the team finder, its defaults, `feature/singles-md-noprior` and the PokeCarlo sim are
untouched. This file is committed before the smoke test and before any pilot training. The smoke-test numbers are added afterwards in the section marked
*(filled in later)*; nothing else changes after this commit.

## 1. Feasibility: pikapro doubles supports Reg M-D, and matches Showdown

- **Reg M-D is supported.** `pikapro.regulations()` lists M-C and M-D, M-D is `current`, and `championsvgc` is the format id for
  `gen9championsvgc2026regmd` (VGC: bring 4 of 6 at team preview, Mega Evolution as a gimmick). So no fall-back to M-C was needed.
- **Teams:** 2,779 pkmn/teams doubles-md teams (already legal under Showdown's Reg M-D validator) go through pikapro's own team pool, which
  rejected **0** of the 2,592 full-spread teams. Generated junk teams (`RandomTeams("championsvgc", "uniform")`) passed `pikapro.validate` on 300 of 300.
- **Pikapro against Showdown, 1,000 games** (`dbl_parity_gen.py` / `dbl_parity_sd.js` / `dbl_parity_cmp.py`). Random legal choices on random pairs of proven teams
  (random play uses the whole move/item/Mega surface: 335 distinct moves used, 156 distinct items, a Mega Evolution in 913 of the 1,000 games, 1,388 Mega
  evolutions). Pikapro plays with Showdown's own Gen 5 PRNG seed, and the same recorded choices are replayed in the pinned Showdown (`59d1ddf`) with the same
  teams and seed. Result: **1,000 of 1,000 games have the same winner and the same turn count; 996 of 1,000 spectator logs are identical line by line**
  (after ignoring cosmetic log text: accent encoding, Showdown's `|-start|..|ability: Flash Fire` announcement, `[miss]` vs `[notarget]`/`-fail`). The other 4
  differ only around a Dondozo whose Tatsugiri is in Commander (pikapro logs a `-miss` against the commanding Tatsugiri for a spread move, Showdown
  logs damage on Dondozo); winner and turn count still agree there. `results/data/2026-12-26/pikapro-doubles-parity.txt`.
- **What the net sees through Showdown equals what it saw in training:** 1,000 games on random proven pairs, 27,113 decisions, observation and action mask compared
  decision by decision between the training env and a `ChannelSession` reading Showdown's text: 6 observation mismatches and 3 mask mismatches (0.02% and
  0.01% of decisions, all in the same one or two games; unknown protocol lines 0). A rare state-tracking divergence in the session reader, not chased further;
  the bridge's own counters (invalid/unavailable/fallback choices) are checked at every evaluation. `pikapro-doubles-obs-parity.txt`.
- The doubles bridge (`dbl_bridge_net.py`) ran 12 games against our bot with 0 invalid, 0 unavailable, 0 fallback and 0 unfinished games. (The singles bridge's
  mask-versus-request comparison is not ported to doubles.)

## 2. Proven teams

Source: pkmn/teams at the pinned commit `505a835`, the `doubles-md` import (`teamfinder/benchmarks/pkmn_teams`). **The repo records no tournament finish**
(its Rating column is empty for VGC; the README tables give only a source), so "preferring ones with a recorded finish" could only use the source tier:

| step | teams |
|---|---|
| doubles-md teams in the import (legal under Showdown's Reg M-D validator) | 2,779 |
| dropped: not a full spread (some set's stat points do not sum to 66) | 187 |
| dropped: rejected by pikapro's `championsvgc` | 0 |
| **left** | **2,592** |

Source tiers of the 2,592: tournament 4 (Tournament Team Dump, Victory Road VGC), curated 626 (Smogon VGC, VGCPastes Featured), community 73 (crob.at, RMT Forum), plain
VGCPastes 1,889. Nothing is dropped for tier (only 4 tournament teams exist); the tier is stored with every team.

**Near-identical groups:** two teams are in one group when they share 5 or more species; groups are the connected components. 1,222 groups: 1,079 single teams, one
chain of **1,017 teams** (39% of all; the metagame's core species link almost everything), then 49, 40, 28, 10, ... . Groups, not teams, are split (seed 9101):

| split | groups | teams | used for |
|---|---|---|---|
| train | 978 | 2,296 (includes the 1,017-team chain) | training only |
| hourly | 61 (5%) | 68 | hourly checks only |
| final | 183 (15%) | 228 | the final test only |

Because groups are components, **no hourly or final team shares 5 species with any training team.** The training script loads only the train ids
(`train_doubles.py` prints the counts; the hourly and final ids are never read). Note the chain means "unseen" teams are the less typical 61% of groups, an
honest but somewhat different population from the common metagame cores. Pool split ids: `results/data/2026-12-26/pikapro-doubles-pool-splits.json`.

## 3. Training (`train_doubles.py`)

Net: MLP 1688 -> 512 -> 512 (tanh), masked policy over the 2,569 joint choices (2,209 move choices, 360 team-preview orders) and a value head. PPO/GAE, reward `ko`,
512 envs x 64 steps, 4 epochs x 4 minibatches, `max_turns` 100. Learning rate 3e-4 decaying (cosine) to 10% over the training budget; an exponential moving average
(EMA, decay 0.998 per update) of the weights is kept and **only the EMA copy is evaluated or tested**.

- **The learner always plays a proven team, a different random one each game** (seat 0 draws from the train split every episode). `--check-only` verifies on recorded
  episodes: all seat-0 teams are proven train teams (1,292 distinct in 1,900 stage-1 episodes), and in stage 2 the opponent seat is train teams or junk only.
- **Stage 1, proven vs junk:** the opponent is `simple_heuristics` piloting freshly generated legal junk teams (4,000 junk teams in the pool). Gate every 5 training minutes: the EMA net,
  greedy, plays 2,000 games against `simple_heuristics` with a different pool of 1,000 junk teams. **Stage 2 starts when the gate is at least 80% in three checks in a row.** If it has not
  passed after 120 training minutes the run stops as STALLED and reports.
- **Stage 2, proven vs proven, both sides learn:** both seats draw random proven train teams. One shared net plays both seats and learns from both: the seat-1 experience of games
  against the live net joins the batch. Half of the self-play envs use the live net as the opponent, the other half up to 3 older checkpoints (the last stage-1 net and a checkpoint every 100
  updates), redrawn every 10 updates. About 10% of the envs stay stage-1 style (proven vs junk with `simple_heuristics`) so the basics are not forgotten.

## 4. Test (pairs of unseen proven teams)

- A **pair** is two different teams (A, B) from one split. The pilot plays A against the other pilot's B, then the pilot plays B against the other's A (teams swapped, so team strength cancels).
  Each orientation is played with the pilot on both seats of the lobby where the bridge allows it. A pair's score is the pilot's win rate over its games; the statistic is the mean over pairs and
  the 95% CI resamples **pairs** (10,000 bootstrap resamples, seed 9001).
- **Hourly check** (EMA net, training-pair set not used): 100 pairs from the hourly split (seed 9201, 62 distinct teams): vs **our bot** `search-d1-allystay` (bring 4) through Showdown with 4 games
  per pair (each orientation as challenger and as guest), and vs **`simple_heuristics`** in the pikapro engine with 20 games per pair (10 per orientation); the same engine test on 100 pairs of **training** teams as a memorization
  gauge. Both opponents are reported separately.
- **Final test, once, final EMA checkpoint only:** 200 pairs from the final split (seed 9202, 181 distinct teams): vs our bot with 8 games per pair (1,600 games), vs `simple_heuristics` with 40 games per pair
  (8,000 games). **The same test on 200 pairs of training teams** (seed 9203, 367 distinct teams) for both opponents; a large gap between training and unseen pairs means memorization.
- **PASS: the net beats our bot on unseen teams, the 95% pair-resampled CI of its win rate above 50%.** The simple_heuristics, train-pair and memorization numbers are reported but do not decide the pass.

## 5. Checks, trends, stopping

- A check every 60 training minutes and one at the end. Trends are judged on **3-check averages**, never on a single check: from check 6 on, the average of the last 3 checks vs our bot is compared with the
  average of the 3 before; if it rose by less than 1 point twice in a row the run stops as PLATEAU. The training cap is the budget (`--hours`, default 12).
- An extension past the cap is recommended only if the last 3-check average is at least 3 points above the previous one; extending is the user's decision, and only the single final test decides pass or fail.
- The final test is run once on the final EMA checkpoint, however the run ended (cap, plateau or manual stop). A STALLED run in stage 1 is not tested; it is reported.

## 6. Play it yourself

`dbl_play.py` starts a local Showdown server if none runs, logs the net in as `PikaNet` with any team (a team file or a pool id) and accepts challenges in
`[Gen 9 Champions] VGC 2026 Reg M-D`; you connect with `https://play.pokemonshowdown.com/~~localhost:8000`. Each battle is saved as `.log` and `.html` replay files.

## 7. Smoke test (done before the hand-over)

10 training minutes in two segments with the real code path: stage 1 for 3.0 minutes (gate checks every minute on 500 games: 67.9%, then 79.5%, so no pass yet), then a **forced
switch to stage 2** (`--force-stage2-minutes 3`, logged as FORCED), a smaller **check** at 5 minutes (20 pairs, 5 engine games per orientation, 1 bot game per direction per
orientation), a **stop** with the `STOP` file at update 191 (6.4 minutes), a **resume** with the same command (stage, weights, EMA, optimizer, checkpoint pool and check history
restored), and the final check at the 10-minute cap (update 273). Both checks had 0 invalid, unavailable, fallback or unfinished games and 0 failed jobs.

- **Speed:** stage 1 about **1,900 games/s**; stage 2 about **1,100 games/s** (both seats learn, more learning per game; time split in stage 2: inference ~31%, learning ~56%, battles ~13%).
  A smoke-sized check (80 bot games and 400 engine games) took ~2.4 minutes, mostly process start-up, so the real hourly check (100 pairs = 400 bot jobs) is estimated at 6-10 minutes.
- **What it learned in 10 minutes** (not evidence of anything): training win rate against `simple_heuristics` on junk teams 87% by update 100 and 91% by update 190; stage-2 self-play seat-0 win rate ~50% against the live net and
  57-58% against older checkpoints (as it should be); on unseen pairs 24% then 28% against `simple_heuristics` and 13.8% against our bot (20 pairs, CIs about +-9 points).
- The check against our bot logs 2 in-game bot error messages per check (the bot's own `tracking.errors`, recovered, not investigated).
- **Estimate for a fair try: 12 training hours** (about 14 hours of wall time with 12 checks): ~0.5 h to pass the stage-1 gate (three 5-minute checks need at least 15 minutes; it passed the 80% line after
  about 3 minutes in the smoke test) and ~11.5 h of stage 2 at ~1,100 games/s = ~46 million games. The basis is the singles run, which needed roughly 12 million games before its curve went flat in a much simpler
  game (one active Pokemon, bring 3, one team); doubles has 2,569 joint choices, bring 4 and 2,592 teams, so 3 to 4 times that is the guess. This is a judgment, not a measurement: a 6-hour run (~23 million games) is only a first read.

## 8. Commands (from the repo root `C:\Users\elias\PycharmProjects\PokeCarlo`)

Start or resume (12 training hours; `-Hours 6` for less): `powershell -NoProfile -ExecutionPolicy Bypass -File .\teamfinder\scripts\pikapro\run_doubles.ps1`.
Stop (saves first): create `vendor\pikapro\work\doubles\STOP` or press Ctrl+C. Force stage 2: create `vendor\pikapro\work\doubles\FORCE_STAGE2`. Results: `vendor\pikapro\work\doubles\evals\eval_NN.json`,
the log `train.log`, and at the end `final_ema.pt` (the net that is tested) and `STOPPED.txt`.

Final test (run by me after you report the run stopped):

    dbl_eval.py --checkpoint vendor/pikapro/work/doubles/final_ema.pt --pair-set final --games 2 --jobs 8 --out <dir>/final_bot.json      then dbl_stats.py bot <dir>/final_bot.json
    dbl_heur_eval.py vendor/pikapro/work/doubles/final_ema.pt final 20 <dir>/final_heur.json                                              then dbl_stats.py heur <dir>/final_heur.json
    the same two with --pair-set train for the memorization gauge

Play the net yourself:
`vendor\pikapro\venv\Scripts\python.exe -I -u teamfinder\scripts\pikapro\dbl_play.py --checkpoint vendor\pikapro\work\doubles\final_ema.pt --team <pool id or a team file>` then open
`https://play.pokemonshowdown.com/~~localhost:8000` and challenge `PikaNet`; replays are saved in `teamfinder\data\runs\pikapro_doubles\replays\`.
