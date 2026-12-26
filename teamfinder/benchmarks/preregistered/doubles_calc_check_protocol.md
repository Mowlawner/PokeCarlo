# Doubles safety check of the 2026-12-26 singles bot fixes (pre-registered 2026-12-26)

Written before any measured game. Branch `feature/singles-bot-fixes`. What is being checked is fix 1, the calc rules
(Parental Bond second hit, Focus Sash / Sturdy in KO chances), which applies in doubles too. Fix 2 (`~megastay`) stays
off. It is opt-in and singles-only anyway. The memory fix (fix 3) is checked separately in item 4. The only games played
before this file was written were two smoke tests of the diagnostic script (6 and 30 games, not used).

## 1. Paired A/B in doubles (primary)

- **Script:** `scripts/experiments/bot_ab.py run doubles-calc search-d1-allystay search-d1-allystay~oldcalc 6000 0 --doubles`
- **Format:** Reg M-D doubles (`doubles-md`).
- **Teams:** a 300-team doubles training pool, `OpponentPool.sample(ctx, 300, seed=20261226)` from the usage prior. This
  is the doubles search's training-stream generator, not the held-out seed 9001. The pool is saved in
  `data/runs/bot_ab/doubles_train_pool.json`.
- **Design:** 6000 pairs of distinct teams (pair seed 0). Each pair is played twice with the same battle and policy seeds
  (CRN 20261226): NEW pilots X against OLD, then OLD pilots X against NEW. That gives 12,000 games. Workers 2, nice 19.
- **Statistic:** NEW's win rate minus 50%, in points, with a t 95% CI over pairs.
- **Rule:** "no clear harm" if the CI is not entirely below 0, i.e. its upper bound is ≥ 0. This is the merge gate the
  user set.

## 2. How often the new rules change the chosen move

- **Script:** `scripts/experiments/endure_diag.py run 1000`.
- **Games:** 1000 new-calc games from the same doubles pool (pair seed 7), both players `search-d1-allystay`.
- **Method:** at every decision the policy is also asked with Sash/Sturdy off and with Parental Bond off, from identical
  random-generator states. A control re-asks with nothing changed and must never differ.
- **Report:** the share of decisions and of games in which each rule changed the order, plus example turns. Descriptive
  only.

## 3. Real Battle Lab check

- **Script:** `scripts/experiments/lab_calc_check.py`.
- **Settings:** the same as `results/2026-12-14-bring-robust.md`:
  - the six doubles teams with real lab results: Dec 11 Top 1 66.9, Search/Top 1 30.9, Anti25 Top 2 Repaired 45.3,
    Top 7 Glimmora 61.0, 1b (Island 2 + Serperior) 44.3, Island 4 44.6;
  - pools: the lab copy (12 × 60) and the pkmn M-C pool (180 × 4);
  - `doubles-mc`, CRN 1, 2 concurrent battles;
  - brings: own and lab-like (`+lab100`).
- **Arms:** old calc means `~oldcalc` on both sides; new calc means the current code on both sides.
- **Scores:** own bring, and the search score (the w = 0.5 blend of own and lab-like, the search default since
  2026-12-14). The blend is the primary score.
- **Report per pool:** sim and real win rate per team, then MAE, bias and Spearman for old and new. Also the per-matchup
  MAE on the lab copy and the paired new − old difference per team.
- **Reading:** "the new calc brings the sim closer to the lab" if the blend's MAE is lower on both pools. "Further" if
  it is higher on both. Otherwise "no clear change". Six teams is a small sample, so this is descriptive and not a merge
  gate. A rules correction is kept for correctness unless item 1 shows clear harm.

## 4. Tests and memory

- **Tests:** the full suite (`.venv/bin/python -m pytest`) must pass.
- **Memory:** `scripts/experiments/mem_probe_doubles.py`. This is an in-process `BattlePool` (the search's runner path),
  6 player pairs, 4 concurrent battles, 8 × 1000 doubles games from the doubles pool. It prints resident memory and the
  number of battles kept after each 1000 games.
- **Rule:** "flat" if no battles are kept and resident memory after 8000 games is within 15% of its value after 2000
  games.

## Recommendation rule

Recommend merging if the tests pass, item 1's CI is not entirely below 0, and memory is flat. The report lists what
would be merged and into which branch, and nothing is merged without the user's yes.
