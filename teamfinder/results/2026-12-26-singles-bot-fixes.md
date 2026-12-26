# Singles bot fixes: Parental Bond, attacks into immunities, hung games (2026-12-26)

- Protocol: `benchmarks/preregistered/singles_bot_fixes_protocol.md`. It was committed before any validation game, and
  addendum 1 before the fix 2 games.
- Branch `feature/singles-bot-fixes`, from `feature/singles-md-noprior` at f834b54. Nothing touches
  `feature/pikapro-trial`. No new search.

## Summary

| fix | what | validation (new vs current bot, 6,000 training pairs, 12,000 games) | decision |
|---|---|---|---|
| 1 | Parental Bond second hit (25%) in the calc, with Focus Sash / Sturdy in KO chances | −0.05 [−0.31, +0.21] points | **kept** (no clear harm) |
| 2 | drop the Mega belief of a foe that stayed a whole turn without Mega Evolving | −0.14 [−0.40, +0.11] points | **not a default** (CI not above 0); opt-in `~megastay` |
| 3 | hung games: memory leak in the battle pool; hang reports; 90 s timeout for 1-game jobs | changes no decision | kept |

**Re-judge, kept fixes (fix 1) on both sides:**
- Every team moves by less than 1 point and every label stays the same: I2T1, I2T2, I1T3, I3T1 and I4T3 are still all
  level with Takeout.
- The Parental Bond gap didn't inflate the Kangaskhan teams. With both bots modeling it, our Kangaskhan plays better too,
  and the two effects cancel.
- **Exploratory** (fix 2 on both sides, not part of the protocol): the three Gyarados teams lose 2.4–3.1 points. Part of
  their edge was the opposing bot's Ground moves into Gyarados.

## Fix 1: Parental Bond (and Focus Sash / Sturdy)

**Rule** (Showdown `data/mods/champions/scripts.ts` and `data/abilities.ts`):
- Mega Kangaskhan's damaging moves hit twice. The second hit's base damage is ×0.25 after the +2, before weather, crit,
  roll, STAB and type.
- Excluded:
  - status moves;
  - moves that are already multi-hit;
  - moves flagged `noparentalbond` (Explosion, Endeavor, Fling, Final Gambit, ...), `charge` (Solar Beam) or
    `futuremove`;
  - OHKO moves;
  - spread hits in doubles.
- Fixed-damage moves hit twice in full.

**What `calc.damage` does now:**
- `rolls` are the totals of both hits, paired by the same random factor. `pb` keeps both hit lists, so `ko_chance` is an
  exact 16×16 convolution.
- Hit 2 sees the target after hit 1:
  - not at full HP, so no Multiscale or Sash;
  - a resist berry or Knock Off's item gone;
  - an intact Disguise popped by hit 1, giving `rolls` = 1/8 chip + hit 2 on Mimikyu-Busted (`pb_popped`).
- **Focus Sash / Sturdy** (not mold-broken): a full-HP holder can't be KO'd by a single hit. Parental Bond's second hit,
  or a multi-hit move, still finishes it.
  - Before this change the bot ignored Sash and Sturdy for every attacker, so this part of fix 1 changes play in all
    games, not only Kangaskhan's.
- The bot counts two contact hits for Rocky Helmet and Rough Skin, and the search rollout marks Disguise popped.
- Per-player old rules for A/B tests: `~nopb`, `~noendure`, `~oldcalc` (both).

**Checks:**
- `calc-check --parental-bond` (new; the bridge sums both hits as the simulator plays them):
  - singles: 287/287 scenarios match roll-for-roll, 257 of them two-hit totals;
  - doubles: 298/298.
  - 13 Parental Bond into intact Disguise scenarios are skipped. Disguise acts outside `getDamage`, so a unit test covers
    it instead.
- Regular `calc-check`: singles 1,990/1,990. Doubles 1,977/1,978, with one mismatch that was already there without these
  changes (Whimsicott Moonblast into Mega Meowstic).
- `tests/test_parental_bond.py` (23 tests) covers:
  - the second hit being a quarter, with totals and the 16×16 KO chance;
  - Sash and Sturdy, and Mold Breaker vs Sturdy (Sash still applies);
  - Disguise;
  - which moves hit twice, spread hits, fixed damage, contact;
  - the calc-check against Showdown.
- Example: Mega Kangaskhan Body Slam on The Last in Line's Weavile was 67–79% in the old calc and is 84–99% now.
  Earthquake into the Sash Chandelure is now a 100% KO.

**Validation:**
- Result: −0.05 [−0.31, +0.21] points over 6,000 pairs, 0 dropped. Most pairs play identically under both rules, hence
  the narrow CI.
- Mega Kangaskhan pairs: +0.25 [−2.54, +3.05] over 197 pairs. Only about 3% of training teams carry Kangaskhanite.
- That's no clear harm, so fix 1 is **kept** and is the default on this branch.

## Fix 2: attacks into an immunity

**Diagnosis** (`scripts/experiments/immunity_diag.py`; I2T1 and I1T3 vs the 300 training teams, 2 games each, both
sides' decisions; fix 1 on):
- 25,642 decisions, 18,160 of them attacks. 476 attacks did nothing to the target in its current forme by the bot's own
  calc.

| cause | count | what the logs show |
|---|---|---|
| free choice scored vs a **believed Mega forme** | 262 | all Ground moves into an on-field Gyarados. The set guesser samples Gyaradosite for our Gyarados, the scorer uses Mega Gyarados (Water/Dark), and Earthquake becomes the top move (e.g. 3.08 vs 1.28 for the best alternative, Ice Punch). |
| Choice-locked | 68 | one move available. The alternative was a switch, scored lower. |
| free, chosen **below** the top value | 101 | softmax sampling (temperature 0.08) picking a lower option, e.g. Low Sweep into Mimikyu at 0.00 when Rage Fist was 0.21 |
| free, every option worth 0 | 43 | the bot expects to faint before acting, so all its moves tie (e.g. Tyranitar vs a faster Mega Salamence) |
| other | 2 | – |

- **Ability immunities** (Levitate, Earth Eater, Flash Fire, Water Absorb, Dry Skin, ...): only 7 of the 476. None was a
  top-scored free choice: they were below-top samples, zero ties or Choice locks.
- So the scorer already handles ability immunities when it believes the ability. The real mistake is the stale Mega
  belief: a foe that has been on the field for a whole turn without Mega Evolving is still scored as its Mega.

**Fix (singles only):**
- A foe that has spent a whole turn on the field without Mega Evolving, while its side still could, is taken not to hold
  its stone. The set guesser re-samples it without the Mega, and it is no longer scored as its Mega forme.
- This covers every type or ability change a Mega would bring.
- Code: `HitCounter.had_full_turn` and `BattleView._stayed_without_mega`; tests in `tests/test_mega_stay.py`.
- On the same diagnostic, Mega-belief attacks into an immunity fall from 262 to 37. The remaining 37 are foes on their
  first turn, which could still Mega Evolve. All attacks into an immunity fall from 476 to 263.

**Validation:**
- Result: −0.14 [−0.40, +0.11] points over 6,000 pairs. The CI is not entirely above 0, so the fix is **not a default**:
  `MEGA_STAY = False`, opt-in per player with `~megastay`.
- One likely reason: in random training pairs, a Mega holder on the field rarely creates this situation, while dropping
  the belief is sometimes wrong when the opponent simply delays its Mega.

## Fix 3: hung games

**Cause: a memory leak.**
- `BattlePool` runners kept every finished battle. Neither poke-env's `Player._battles` nor our per-battle tracking was
  ever cleared.
- Measured: about 170 MB per 1,000 games per process (841 MB after 4,000 games).
- An island plays 224,000 games on 2 workers, so each worker would reach about 19 GB on this 26 GB Mac.
- That matches what the search showed:
  - workers in state U (waiting on paging) at 11–25% CPU, with Showdown idle;
  - stalls concentrated late in each island (island 1 generation 49, island 2 generations 49–50, island 3 generation 50);
  - timed-out jobs that succeeded on retry with a fresh player pair (only 7 of about 150 timeouts failed twice).
- A 40,000-game replay of the islands' candidates against training opponents, on fresh processes (about 3.4 GB per
  worker by the end), had no hang.
- I didn't reproduce an actual hang. The cause is inferred from the measured growth and the pattern above.

**Fixes:**
- **Leak:** battle-pool runners now drop finished battles and their tracking at the start of each match
  (`MatchRunner.keep_battles = False`). Over 4,000 games memory stays flat at about 166 MB, at the same speed.
  Standalone runners keep their battles for callers that read them afterwards. A timed-out player pair is now
  disconnected. Tests in `tests/test_battle_memory.py`.
- **Hang report:** on a timeout, `MatchRunner.report_hang` appends to `data/runs/hangs.jsonl` (env `TF_HANG_LOG`):
  - both teams and policies, and the CRN arguments;
  - for each unfinished battle: turn, battle seed, the last 40 protocol lines, and each side's decision count, total time
    and slowest decision.
  - Decisions over 10 s go to `slow_decisions.jsonl`.
  - Tested by forcing a timeout.
- **Timeout:** 1-game jobs now time out after 90 s (60 + 30 per game, at most 300 s) instead of 300 s.
- In all the games played since (two 12,000-game validations, the diagnostics and 40,480 re-judge games), no hang or slow
  decision was logged.

## Re-judge (step 5): a correction, not a fresh test

- Fix 1 is on for both sides. Same 184 held-out opponents and shared seeds as the 2026-12-25 judge, 20 games each.
- These opponents and seeds were used to select and report the finalists, so this corrects the 2026-12-25 numbers and is
  not a fresh test.
- "vs Takeout" uses the protocol's Bonferroni adjustment over the original 12 finalists. The real-team column is the 34
  real pkmn teams, unadjusted.

| team | old win % | new win % [95% Wilson] | new − old, same seeds [95%] | vs Takeout, new [adj. CI] | label | vs Takeout, old [adj.] | real 34: old → new | vs Takeout on real 34, new [95%] |
|---|---|---|---|---|---|---|---|---|
| Takeout | 68.6 | 68.9 [67.4, 70.4] | +0.2 [−0.1, +0.5] | – | – | – | 75.6 → 76.0 | – |
| The Last in Line | 48.7 | 48.9 [47.3, 50.5] | +0.2 [−0.3, +0.8] | −20.0 [−26.7, −13.3] | worse | −20.0 | 43.1 → 44.1 | −31.9 [−42.6, −21.3] |
| I2T1 | 70.8 | 71.4 [69.9, 72.8] | +0.6 [+0.3, +0.9] | +2.5 [−3.3, +8.3] | level | +2.2 | 67.1 → 68.2 | −7.8 [−16.6, +1.0] |
| I2T2 | 70.4 | 70.6 [69.1, 72.1] | +0.2 [−0.2, +0.6] | +1.7 [−4.2, +7.7] | level | +1.8 | 70.7 → 70.7 | −5.3 [−14.6, +4.0] |
| I1T3 | 68.5 | 68.2 [66.6, 69.6] | −0.4 [−1.8, +1.1] | −0.7 [−6.8, +5.3] | level | −0.1 | 69.7 → 71.6 | −4.4 [−12.8, +4.0] |
| I3T1 | 66.6 | 67.1 [65.5, 68.6] | +0.4 [−0.3, +1.2] | −1.8 [−7.8, +4.1] | level | −2.0 | 64.0 → 64.3 | −11.8 [−19.7, −3.8] |
| I4T3 | 66.2 | 66.7 [65.2, 68.2] | +0.5 [−0.7, +1.7] | −2.2 [−8.1, +3.8] | level | −2.4 | 65.6 → 66.6 | −9.4 [−17.4, −1.5] |

- The 2026-12-25 conclusion stands after the correction: the finalists beat The Last in Line, none beats Takeout, and on
  the 34 real teams every finalist is behind Takeout (I3T1 and I4T3 clearly).
- **The Parental Bond caveat is resolved.** The Kangaskhan teams (I1T3, I3T1, I4T3) move by −0.4 to +0.5 points.

**Exploratory, not part of the protocol** (fix 1 + fix 2 on both sides, `~megastay`; compared with the fix-1 re-judge):

| team | fix 1 % | fix 1+2 % | difference, same seeds [95%] | vs Takeout [adj. CI] | real 34 → |
|---|---|---|---|---|---|
| Takeout | 68.9 | 69.0 | +0.2 [−0.2, +0.5] | – | 76.0 → 75.6 |
| I2T1 | 71.4 | 69.0 | −2.4 [−3.5, −1.4] | −0.1 [−5.7, +5.6] | 68.2 → 66.2 (vs Takeout −9.4 [−18.0, −0.9]) |
| I2T2 | 70.6 | 68.0 | −2.7 [−3.7, −1.6] | −1.1 [−7.0, +4.8] | 70.7 → 67.2 |
| I1T3 | 68.2 | 65.1 | −3.1 [−4.4, −1.8] | −4.0 [−10.1, +2.2] | 71.6 → 68.1 |

- The three Gyarados teams were getting about 2.5–3 points from the opposing bot's Ground moves into Gyarados. Without
  them, the Salamence teams' small lead over Takeout disappears.
- The fix doesn't help the bot in general (fix 2 validation), but it does remove a bias in how these particular teams are
  rated.

## Files

- Code:
  - `teamfinder/calc.py` (Parental Bond, endurance, per-player rule switches);
  - `calccheck.py`, `tools/bridge.js`, `cli.py` (`calc-check --parental-bond`);
  - `bot/greedy.py`, `bot/search.py`, `bot/state.py` (fix 2, opt-in);
  - `battle.py` (hang reports, `keep_battles`, policy `~` options);
  - `battlepool.py` (timeout, CRN jobs, leak).
- Scripts:
  - `scripts/experiments/bot_ab.py`, `immunity_diag.py`, `hang_repro.py`, `rejudge_report.py`;
  - `noprior_judge.py` (`NOPRIOR_JUDGE_DIR`, `NOPRIOR_JUDGE_PILOT`).
- Data in `results/data/2026-12-26/`:
  - A/B results (`bot_ab_fix1.json.gz`, `bot_ab_fix2.json.gz`);
  - immunity events before and with fix 2;
  - re-judge tables and per-opponent JSON;
  - the reproduction log.
