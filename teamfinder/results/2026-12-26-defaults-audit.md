# Defaults without a gain test: hazard terms and Beat Up combo, on vs off (2026-12-26)

Protocol, committed before any game: `benchmarks/preregistered/defaults_audit_protocol.md` (f054f99). Branch
`feature/defaults-audit` off `master` at 924ddc4. Data: `results/data/2026-12-26/bot_ab_hazards.json.gz`,
`bot_ab_beatup.json.gz`, `defaults_audit_reports.txt`. Nice 19, 2 workers, `search-d1-allystay` on both sides, CRN, sides
swapped. Off switches: `~nohazards`, `~nobeatup`.

## Summary

| default | on − off | rule | outcome |
| --- | --- | --- | --- |
| singles hazard terms | ON share − 50% = **−0.25 [−0.56, +0.06]** points, 6000 pairs, 12,000 games | off only if the CI is entirely below 0 | **stays on** (CI includes 0) |
| Beat Up partner combo (4 teams, descriptive only) | ON share − 50% = **−3.68 [−4.59, −2.78]**; Beat Up teams' win rate on − off **−7.4 [−9.2, −5.6]** | descriptive (fewer than 10 teams) | **switched off by default** (your decision, 2026-12-26); opt-in `~beatup` |
| `--tech-rate 0.05` | not tested | needs paired full searches | unchanged |

## 1. Singles hazard terms

The Dec 14 audit on `feature/singles-hazards` isn't a valid test of master's code: its primary arm (`full`) isn't on
master, its `basic` vs `none` figure was a reference arm on an older bot, and its design differed (see the protocol). So
I ran a new test.

**Design:**
- 6000 pairs from the 300-team singles training pool, each played twice with the same seeds: ON pilots X against OFF,
  then OFF pilots X against ON.
- 0 failed jobs.

**ON win rate − 50% = −0.25 [−0.56, +0.06] points.** The CI is not entirely below 0, so the hazard terms stay on, as
the rule says.
- The point estimate is slightly negative, and the upper bound is only +0.06. So there is no sign that the terms help
  in this pool. The Dec 14 reference figure (+0.15 [+0.01, +0.30], on finalists against fixed opponents) is not
  reproduced here.
- The two designs differ (training pool and swapped sides here; finalists and fixed `basic` opponents there).
- The audited `full` model on `feature/singles-hazards`, with seven tested fixes, remains unmerged and untested against
  master.

## 2. Beat Up partner combo (doubles)

**Teams:** every team with Beat Up plus a Justified partner. There are **4**, under 10, so this is descriptive only:
- three searched mono-Grass teams in `my_teams.txt` (Whimsicott + Virizion);
- one pkmn M-C pool team, played under M-D rules (`pkmn-126cd1c6`: Whimsicott + Absol @ Absolite Z).

The doubles training pool, the Battle Lab copy, the M-D smoke pool and the pkmn M-D pool have none.

**Design:**
- Each of the 4 teams plays each of the 300 doubles training-pool teams, 5 games per pair with different seeds, sides
  swapped. That gives 1200 pairs and 12,000 games.
- 6000 distinct pairs aren't possible with 4 teams, so this is the closest equivalent.
- 0 failed jobs.

| Beat Up team | win rate, combo on − off (points) |
| --- | --- |
| Search Mono Grass / Beat Up Top 3 | −6.3 [−10.2, −2.5] |
| Search Mono Grass / Beat Up Top 1 | −3.5 [−6.8, −0.1] |
| Search Mono Grass / Beat Up Top 5 | −1.6 [−5.2, +2.0] |
| pkmn-126cd1c6 (Whimsicott + Mega Absol-Z) | **−18.1 [−21.4, −14.7]** |
| **all four** | **−7.4 [−9.2, −5.6]** |

The combo costs the teams that it is meant to help. All four point estimates are negative, and three CIs exclude 0.

**A likely bug behind the −18 (a hypothesis, not yet checked in logs):**
- Mega Absol-Z's ability is Sharpness, not Justified (Showdown dex).
- `_beatup_ally_value` checks the partner's current ability (`ally.calc.ability == "justified"`). It ignores that a
  partner Mega Evolving this turn, or already a Mega, loses Justified.
- If so, Whimsicott spends its turns hitting its own Absol for no Attack boost.

The Virizion teams lose less, but still lose. There the value function probably overrates the boost against what
Whimsicott's own turn (Tailwind, Moonblast) is worth. That is also unchecked.

**By the protocol** (descriptive, fewer than 10 teams), the test alone did not switch the default off. My recommendation
was to switch it off; four teams is a small sample, but the effect is large and consistent.

**Decision (2026-12-26, after review):** the combo is **off by default** (`GreedyPolicy.beatup_combo = False`) and stays
available as the opt-in policy option `~beatup` (`~nobeatup` still means off). Reason: the result above, −7.4
[−9.2, −5.6] on every team that has the combo, with no team better off. The hazard terms stay on. Before switching the
combo back on, fix the Mega/ability check and re-run this A/B.

## 3. Not tested: `--tech-rate 0.05`

It changes what the search proposes, not how a team plays, so a bot A/B can't test it. A fair test is paired full
searches with and without it (same seeds, held-out comparison of the finalists). Not run now.

## Also found

**Post-game reseed popups.**
- 61 "`/editbattle reseed` … not in that room" warnings appeared in this run (24,000 games) and 55 in the doubles calc
  check (about 70,000 games). There were none in the two older logs I checked (`bot_ab_fix1.log`,
  `choice_lock_power.log`).
- Cause, from reading the code: `drop_finished()` forgets a finished battle's tag. A stray message that arrives for that
  room afterwards looks like a new battle, so the bot tries to reseed a room it has already left.
- The games themselves are seeded normally, since a player can't be "not in the room" during its own battle.
- **Side effect:** each such message re-adds a little per-battle state. Separately, `GreedyPolicy._battle_rngs` (three
  `random.Random` per battle) is never cleaned up. Together they are a plausible cause of the ~4 MB per 1000 games drift
  seen in `2026-12-26-doubles-calc-check.md`.
- **Fixed (2026-12-26, after review):** `drop_finished` now remembers the tags it forgets (the last 4096) and calls the
  policy's new `end_battle(tag)`, which frees `_battle_rngs`, `preview` and `own_bring` for that battle. Messages for a
  remembered tag are ignored, so they no longer re-seed the policy or re-create the battle. Test:
  `tests/test_battle_memory.py::test_late_messages_for_dropped_battles_are_ignored_and_policy_state_freed`.
- **Fixed seeds unchanged.** `scripts/experiments/leak_determinism.py`: 240 singles + 240 doubles CRN jobs (1- and 5-game,
  960 games), in-process pool of 6 pairs, played twice on the old code and twice on the fixed code
  (`results/data/2026-12-26/leak_determinism.txt`). Every job result the fixed code gave, the old code also gave. 3 of
  480 jobs (singles 196, doubles 86 and 185) flip between the same two outcomes from run to run **in both versions**: a
  pre-existing source of run-to-run variation that this fix neither causes nor removes. No stray message arrived in
  these runs, so the ignore path is covered by the unit test, not by these games.
  Policy generators left after the runs: 960 on the old code, 28 on the fixed code (the last job of each player).
- **Memory probe after the fix** (`scripts/experiments/mem_probe_doubles.py`, same settings as the doubles calc check:
  8 × 1000 doubles games, 6 pairs, 4 concurrent; `results/data/2026-12-26/mem_probe_doubles_after_fix.txt`):

  | games | 1000 | 2000 | 3000 | 4000 | 5000 | 6000 | 7000 | 8000 |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | RSS before the fix (MB) | 221 | 217 | 230 | 232 | 236 | 241 | 243 | 246 |
  | RSS after the fix (MB) | 196 | 204 | 145 | 220 | 154 | 229 | 156 | 149 |
  | stray messages ignored (cumulative) | 6 | 25 | 55 | 95 | 152 | 179 | 200 | 219 |

  - Battles kept stay at 12 and there were 0 failed jobs.
  - The before-fix series rose steadily, about 4 MB per 1000 games. The after-fix series has no upward trend.
  - It swings by up to 80 MB between steps because the Mac was under load during steps 4-7 (those steps took 220-410 s
    instead of about 120 s), and macOS compresses idle pages, so `ps` RSS is noisy here. "No upward trend" is the
    claim, not a precise slope.
  - This probe plays without CRN, so the policy generators never grew in it. That leak is shown by the determinism runs
    above: 960 generators left on the old code, 28 on the fixed code.
  - Stray messages are frequent: 219 in 8000 games. Before the fix, each of them re-created a battle entry.

## Tests

Full suite on this branch: 443 passed (440 on master, plus the two switch tests and the stray-message test).
