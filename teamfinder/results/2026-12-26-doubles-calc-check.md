# Doubles safety check of the singles bot fixes (2026-12-26)

Protocol, committed before the measured games: `benchmarks/preregistered/doubles_calc_check_protocol.md` (8622fa1).
Branch `feature/singles-bot-fixes`. Data: `results/data/2026-12-26/` (`bot_ab_doubles_calc.json.gz`,
`doubles_train_pool.json.gz`, `endure_diag_doubles.json`, `lab_calc_check*.json*`, `lab_calc_check_analysis.txt`,
`mem_probe_doubles.txt`). All runs: nice 19, 2 workers or 2 concurrent battles, `~megastay` off. One resumable script ran
them in order (`data/runs/doubles_check.sh`, about 1 h 40 min of games in total).

What changes in doubles is fix 1, the calc rules: Parental Bond's 25% second hit, and Focus Sash / Sturdy in KO chances.
Fix 2 (Mega-stay) is opt-in and singles-only. Fix 3 (the battle-pool memory leak) is format-independent and is checked
in section 4.

## Summary

| check | result | rule | passes |
| --- | --- | --- | --- |
| doubles A/B, new vs old calc | **+0.07 [−0.29, +0.43]** points, 6000 pairs, 12,000 games, 0 failed jobs | CI not entirely below 0 | yes |
| Sash/Sturdy changed the chosen order | 2.58% of decisions, 24.8% of games | descriptive | – |
| real lab, blend MAE (lab copy / pkmn M-C) | old 12.05 / 10.88 → new 11.98 / 10.48 | lower on both = "closer" | closer, but negligibly |
| full test suite | 440 passed | all pass | yes |
| memory, 8000 doubles games | 217 → 246 MB (+13%) from 2000 to 8000 games | within 15% | yes |

**Recommendation: merge** (details and the branch question are at the end). No harm shows in doubles. The rules are
Showdown-exact corrections, and the lab fit doesn't move.

## 1. Doubles A/B (primary)

- **Format and teams:** Reg M-D doubles. The teams are a 300-team doubles training pool drawn from the usage prior
  (`OpponentPool.sample`, seed 20261226, the doubles search's training-stream generator, not held-out seed 9001).
- **Design:** 6000 pairs of distinct teams. Each pair is played twice with the same seeds (CRN): NEW
  (`search-d1-allystay`) pilots X against OLD (`search-d1-allystay~oldcalc`), then OLD pilots X against NEW.

**NEW win rate − 50% = +0.07 [−0.29, +0.43] points** over 6000 pairs (12,000 games). The CI is not entirely below 0, so
there is no clear harm. It also doesn't show a gain. For comparison, the singles test gave −0.05 [−0.31, +0.21].

The pool is dominated by Focus Sash (185 of 300 teams carry one; 5 have a Sturdy user). Only 1 of 300 has Mega
Kangaskhan, so this A/B mainly tests the Sash/Sturdy rule. Parental Bond in doubles is backed by the calc-check (298/298
two-hit scenarios match Showdown) more than by games.

## 2. How often the rules change the chosen move

- **Games:** 1000 new-calc games from the same pool, with different pairs from the A/B. Both players are new calc.
- **Method:** at every decision the policy is asked three more times from identical random-generator states: with
  Sash/Sturdy off, with Parental Bond off, and with nothing off as a control.

| rule switched off | decisions with a different order | games with at least one |
| --- | --- | --- |
| Focus Sash / Sturdy | **488 of 18,883 (2.58%)** | **248 of 1000 (24.8%)** |
| Parental Bond | 5 (0.03%) | 4 (0.4%) |
| control (nothing off) | 0 | 0 |

The control never differs, so the counts are the rules' effect and not noise in the procedure. The rule works in both
directions: it changes how the bot values hitting a full-HP Sash holder, and how it values its own Sash holders against
the attacks it fears.

Example turns, played order vs the order with Sash/Sturdy off:
- **Excadrill + Tyranitar vs Excadrill @ Focus Sash + Tyranitar, all at full HP:** played Iron Head into Tyranitar plus
  Protect. Without the rule it would have used High Horsepower into the Sash Excadrill, which can't be OHKO'd from full HP.
- **Incineroar + Mega Staraptor vs Excadrill @ Focus Sash (full) + Staraptor (44%):** played Flare Blitz into the
  Excadrill and Brave Bird into Staraptor. Without the rule it would have swapped targets: Flare Blitz into Staraptor and
  Close Combat into the Sash Excadrill.
- **Basculegion + Mega Scovillain vs Volcarona @ Focus Sash + Drampa:** played Wave Crash plus Overheat, both into the
  Volcarona. Without the rule it would have used Wave Crash into the Volcarona plus Rage Powder.

I didn't score these changes one by one as better or worse play. The A/B in section 1 is the aggregate answer: no
measurable change in win rate.

## 3. Real Battle Lab check

- **Settings:** as in `results/2026-12-14-bring-robust.md`: the six doubles teams with real lab results, `doubles-mc`,
  CRN 1, `search-d1-allystay`.
- **Pools:** the lab copy (12 opponents × 60 games) and the pkmn M-C pool (180 × 4).
- **Arms:** old calc means `~oldcalc` on both sides; new calc means the current code on both sides. Each was run with
  our bot's own bring and with the lab-like bring.
- **Score:** the "blend" is the search's score since 2026-12-14, the 50/50 mix of the two brings.

Win % (sim) against real:

| team | real | lab copy: old own | new own | old blend | **new blend** | pkmn M-C: old own | new own | old blend | **new blend** |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Dec 11 Top 1 (no prior) | 66.9 | 65.0 | 65.0 | 59.6 | 59.4 | 64.0 | 63.2 | 59.7 | 59.9 |
| Search/Top 1 | 30.9 | 54.3 | 52.4 | 47.7 | 48.7 | 56.8 | 54.7 | 48.8 | 48.2 |
| Anti25 Top 2 Repaired | 45.3 | 67.9 | 65.4 | 56.0 | 54.4 | 59.6 | 58.8 | 51.1 | 50.8 |
| Top 7 Glimmora | 61.0 | 67.4 | 66.2 | 61.3 | 60.8 | 64.6 | 66.0 | 60.8 | 61.5 |
| 1b (Island 2 + Serperior) | 44.3 | 78.5 | 77.8 | 68.3 | 68.8 | 75.3 | 74.9 | 65.8 | 65.1 |
| Island 4 | 44.6 | 61.1 | 61.1 | 57.7 | 57.5 | 64.2 | 62.8 | 57.3 | 56.3 |

| score | lab copy: MAE / bias / Spearman | per-matchup MAE (65 cells) | pkmn M-C: MAE / bias / Spearman |
| --- | --- | --- | --- |
| old calc, own bring | 17.49 / +16.86 / +0.20 | 26.94 | 16.20 / +15.24 / +0.14 |
| new calc, own bring | 16.45 / +15.82 / +0.26 | 26.65 | 15.78 / +14.55 / +0.31 |
| old calc, blend | 12.05 / +9.62 / +0.31 | 20.58 | 10.88 / +8.41 / +0.31 |
| **new calc, blend** | **11.98 / +9.44 / +0.31** | 20.78 | **10.48 / +8.13 / +0.31** |

- **Does the new calc bring the sim closer to the lab?** By the pre-registered reading, yes: the blend's MAE is lower on
  both pools. But the gains are 0.07 and 0.40 points, well inside game-to-game noise. The per-matchup MAE is 0.2 worse,
  and the blend's Spearman is unchanged. **In practice the new calc leaves the lab gap where it was.** The overrating
  (bias +8 to +10 under the blend, 1b still +21 to +25) comes from elsewhere, mainly the bring, as on 2026-12-14.
- **With our own bring,** the new calc lowers five or six of the teams by 0–2.5 points, which brings them slightly
  closer to the lab (MAE −1.0 / −0.4).
- **Paired new − old per team** (over opponents, same seeds; `lab_calc_check_analysis.txt`): 22 of 24 CIs include 0.
  The two that don't are both Search/Top 1: lab copy with the lab-like bring +3.9 [+1.2, +6.6], and pkmn M-C with own
  bring −2.1 [−4.1, −0.0]. They point in opposite directions, and two of 24 is about what chance gives.
- **Old calc vs 2026-12-14:** today's old-calc numbers are within 0.4 points of the 2026-12-14 report's
  mechanics-only and blend columns for every team and pool (e.g. 1b 78.5 vs 78.5 own, Search/Top 1 54.3 vs 54.0). Later changes such as the
  singles-default Choice-lock model have barely moved doubles.

## 4. Tests and memory

- **Full suite:** 440 passed (107 s), run before the experiments.
- **Memory:** an in-process `BattlePool` (the search's runner path), 6 player pairs, 4 concurrent battles, 8 × 1000
  one-game doubles jobs:

| games | 1000 | 2000 | 3000 | 4000 | 5000 | 6000 | 7000 | 8000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| resident MB | 221 | 217 | 230 | 232 | 236 | 241 | 243 | 246 |

- **Flat by the pre-registered rule:** +13% from 2000 to 8000 games, within 15%. Before the fix the singles probe grew
  by about 170 MB per 1000 games per worker. 0 failed jobs.
- **Two things to state plainly:**
  - **Battles kept are 12, not 0.** The protocol says "no battles kept", but each of the 12 players keeps its last
    finished battle until its next job starts, where `drop_finished()` clears it. The count is constant at one per
    player and doesn't grow.
  - **A small residual drift remains,** about 4 MB per 1000 games after warm-up. That is 2–3% of the old leak. A search
    of a few hundred thousand games per worker could add a few hundred MB at that rate, if it keeps going linearly
    rather than levelling off. It isn't a blocker, but it is worth a longer probe if a long doubles search ever grows
    in memory.

## Recommendation and what would be merged

Under the pre-registered rule, the branch should be merged: the tests pass, the doubles CI is not entirely below 0, and
memory is flat.

**Commits:** `feature/singles-bot-fixes` would be merged. It has 9 commits on top of `feature/singles-md-noprior`:
- `7f4301a` calc: Parental Bond and Focus Sash / Sturdy in KO chances (fix 1, kept);
- `8371e14` singles pre-registration; hang reports, 90 s 1-game timeout, CRN jobs, A/B and diagnostic scripts;
- `74c3da4` the memory-leak fix (fix 3);
- `bcc174b` and `aee485c`: fix 2 (Mega-stay), off by default and opt-in with `~megastay`;
- `a15c76e` the singles results report and the re-judge;
- `8622fa1` this check's pre-registration and scripts;
- the report commit for this file.

**Into which branch:**
- Neither branch has a PR yet. `feature/singles-md-noprior` is itself 152 commits ahead of `master`, a long unmerged
  stack. It includes `feature/pkmn-teams-opponents`, `noprior-long-mac` and the `wip/travel-2026-12-11` history.
- So a PR of `feature/singles-bot-fixes` into `master` would bring in about 160 commits, not just these 9.
- Proposed: two stacked PRs, merged in order with merge commits:
  1. `feature/singles-md-noprior` → `master`;
  2. `feature/singles-bot-fixes` → `feature/singles-md-noprior` (or → `master` after the first is merged).
- Alternatively, only the second PR, into `feature/singles-md-noprior`, if `master` should wait.

`feature/pikapro-trial` is not touched by either. Nothing is merged without your yes.
