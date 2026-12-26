# Pre-registered: singles bot fixes, validation and re-judge (2026-12-26)

Committed before any validation or re-judge game. Branch `feature/singles-bot-fixes`, from `feature/singles-md-noprior`
at f834b54. Nothing here touches `feature/pikapro-trial`. No new search.

## The fixes
1. **Parental Bond** (rules correction, commit 7f4301a).
   - Mega Kangaskhan's second hit is modeled at 25% power (Showdown's Champions mod), with KO chances over both hits.
   - The second hit sees the target after the first: Disguise popped, no longer at full HP, a resist berry or Knock Off's
     item gone.
   - Two contact hits count for Rocky Helmet and Rough Skin.
   - Moves that don't hit twice follow Showdown.
   - The same commit makes **Focus Sash and Sturdy** count in KO chances: a single hit can't KO a full-HP holder.
   - `calc-check --parental-bond` matches Showdown on two-hit totals.
   - Old rules: `<policy>~oldcalc`.
2. **Attacks into an immunity.**
   - The cause is diagnosed first: Choice-locked repeats vs free choices, with scores, beliefs and predicted switches
     logged.
   - The fix, if any, is fixed in an addendum below before its validation games.
3. **Hung games.**
   - A hang report (teams, policies, CRN seeds, last 40 protocol lines, decision times) is written to
     `data/runs/hangs.jsonl` when a job times out.
   - Slow decisions (> 10 s) are logged.
   - The 1-game job timeout drops from 300 s to 90 s (60 s + 30 s per game, at most 300 s).
   - Not validated by win rate: it changes no decision.

## Validation (step 4): new bot vs current bot
- Script: `scripts/experiments/bot_ab.py`.
- Pairs (X, Y) of distinct teams are drawn from the 300-team **training** pool (seed 0; 6,000 pairs).
- Each pair is played twice with the same battle and policy seeds (CRN 20261226): NEW pilots X and OLD pilots Y, then
  OLD pilots X and NEW pilots Y. X is player A in both runs, so the seeds are identical.
- Statistic: per pair, NEW's share of the two games minus 50% (ties count half). Report the mean over pairs in points
  with a 95% t CI over pairs. A pair with a failed job is dropped.
- Both sides use `search-d1-allystay`, the singles default. In singles it plays the greedy scorer.
- **Fix 1:** NEW = `search-d1-allystay`, OLD = `search-d1-allystay~oldcalc`.
  - **Keep** if the tests pass and there is no clear harm, i.e. the 95% CI is not entirely below 0.
  - Reported as well: the subset of pairs where either team has a Mega Kangaskhan.
- **Fix 2:** NEW = the fix on, OLD = the fix off.
  - Both sides use fix 1 if fix 1 was kept, otherwise neither does.
  - **It becomes a default on this branch only if the 95% CI is entirely above 0.**
- 2 workers, nice 19. Fix 1 and fix 2 are tested separately, in that order.

## Re-judge (step 5): a correction, not a fresh test
- The kept fixes are on for both sides.
- Teams: Takeout, The Last in Line, I2T1, I2T2, I1T3, I3T1, I4T3, against the same 184 held-out opponents with the same
  shared seeds as the 2026-12-25 judge (`noprior_judge.py`, 20 games each, CRN 1 shared).
- Report:
  - old and new win rates;
  - the paired difference vs Takeout with the CI Bonferroni-adjusted for the original 12 finalists (two-sided level
    0.05/12, t with 183 df);
  - the 34 real teams separately.
- These opponents and seeds were already used to select and report the finalists, so the result is a **correction** of
  the 2026-12-25 numbers, not a fresh test.

## Addendum 1 (before any fix 2 validation game)
- **Fix 1 validation done:** −0.05 [−0.31, +0.21] points over 6,000 pairs (12,000 games, 0 dropped). The Mega Kangaskhan
  subset is +0.25 [−2.54, +3.05] over 197 pairs. There is no clear harm, so **fix 1 is kept** and is on for both sides
  in the fix 2 test and the re-judge.
- **Fix 3 found:** the stalls came from battle-pool runners keeping every finished battle, about 170 MB per 1,000 games
  per worker (commit 74c3da4). This changes no decision.
- **Fix 2 diagnosis** (`immunity_diag.py`; I2T1 and I1T3 vs the training pool, 2 games each, both sides diagnosed):
  - Of 18,160 attacks, 476 went into an immunity in the target's current forme. Ability immunities: 7.
  - 262 were free choices scored against a believed Mega forme. The SetGuesser samples Gyaradosite, the bot scores
    Mega Gyarados (Water/Dark), and Earthquake becomes its top move: for example 3.08 vs 1.28 for the best alternative.
  - 68 were Choice-locked, with switching as the alternative.
  - 146 were other free choices: 101 picks below the top value (softmax temperature 0.08), and 43 ties where every
    option scored 0 (the bot expects to faint before acting).
- **Fix 2 (singles only):**
  - A foe that has spent a whole turn on the field without Mega Evolving, while its side still could, is taken not to
    hold its stone. The set guesser re-samples it without the Mega, and it is no longer scored as its Mega forme.
  - This covers every type or ability change a Mega would bring.
  - Implementation: `bot/state.py` (`HitCounter.had_full_turn`, `BattleView._stayed_without_mega`, `MEGA_STAY`). Off
    with `~nomegastay`.
  - Check on the same diagnostic: Mega-belief attacks into an immunity fall from 262 to 37 (foes on their first turn).
- **Fix 2 validation:** NEW = `search-d1-allystay`, OLD = `search-d1-allystay~nomegastay`, both with fix 1, run with
  `bot_ab.py run fix2 ...` (6,000 pairs, seed 0, as for fix 1).
  - **Default on this branch only if the 95% CI is entirely above 0.** Otherwise `MEGA_STAY` is set to False.
