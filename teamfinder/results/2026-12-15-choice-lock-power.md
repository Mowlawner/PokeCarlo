# Illusion determinism fix, and the powered Choice-lock test: choice_lock is now the singles default (2026-12-15)

Follow-up to `results/2026-12-15-choice-lock.md`.
- Protocol: `benchmarks/preregistered/choice_lock_power_protocol.md`, committed and pushed (24ceebd) before any game.
- The determinism fix (1f7ca5a) was committed before the protocol.
- Scripts: `scripts/experiments/illusion_replay.py` and `choice_lock_power.py`.
- Data: `results/data/2026-12-15/choice-lock-power*`.

## Summary
- **Nondeterminism found and fixed.** An `id()`-keyed damage memo served freed temporary views' calcs to other Pokémon.
  This hit the opponent's view of our Zoroark-Hisui disguised as our Mimikyu.
  - Before the fix, the full I1T3 arm replayed twice in one process differed in 22 of 1,700 games. After the fix, 0 of
    1,700 differ, and the same holds for I2T2.
  - Tests: one fails on the old code every time. A battle-level memo audit fails within six games on the old code.
- **Powered test: pass.** With the Choice holder always brought, on − off pooled over 5 arms is **+0.8 [+0.3, +1.2]**.
  The lower bound is above 0 and no arm drops significantly. As pre-registered, **`choice_lock` is now the singles
  default**. Doubles stays off.
- **Exploratory (not pre-registered).** Forcing the Scarf holder in beats our scorer's own pick by about 5–6 points for
  I1T5, I2T1 and I2T3, while it loses for I1T1 and Takeout (b). The bring scorer seems to underrate some Scarf holders.

## 1. The nondeterminism (I1T3, I2T2)
**Hunt**
- Replaying the differing opponents in a fresh process gave identical games, run after run.
- Replaying the **whole** I1T3 arm (34 × 50) twice in one process differed in **22 of 1,700** games. Genders and
  usernames were normalised out first; Showdown rolls gender before the CRN reseed, and it is cosmetic here.
- Every divergence was an opponent's move choice into our Mimikyu. For example, Venusaur chose Earth Power in one pass
  and Sludge Bomb in the other, from the same position.

**Cause**
- `BattleView.dmg` memoised on `(id(attacker view), id(defender view), move, ...)`.
- The views built for an intact Disguise (`MonView.busted()`) and for a hidden Illusion user (`illusion_view()`) are
  temporaries, freed right after the calc.
- CPython reuses a freed object's address at once, so the next temporary can carry the same id. It was then served the
  previous Pokémon's damage: a busted Mimikyu got the hidden Zoroark's numbers, and the reverse.
- I1T3 and I2T2 are the only finalists with both Mimikyu and Zoroark-H.
- Whether an id is reused depends on the process's allocation history. That is why short replays repeated themselves,
  while long runs depended on which arms had run before.

**Fix** (`bot/state.py`)
- Each memo entry now keeps both views alive, so their ids cannot be handed to another Pokémon while the memo exists.
- The search's content-keyed memo (`_calc_key`) uses stat values instead of `id(stats)`. It costs 0.44 µs per key against
  0.10 µs, negligible next to a calc.

**Tests**
- `tests/test_calc_memo_ids.py`: alternating busted / hidden-Zoroark temporaries must each get a fresh calc's damage. It
  fails on the old code every time.
- `tests/test_crn.py::test_damage_memo_matches_fresh_calcs_in_illusion_battles`: in real battles (forced Zoroark lead
  disguised as Mimikyu), every damage a view returns must match a fresh calc. It fails on the old code within six games.
- `test_illusion_and_disguise_team_replays_identically`: identical-seed runs, at concurrency 1 and 2, give the same games.
  It is kept as a guard, but on its own it doesn't catch this bug, because in a fresh process the wrong hits repeat
  identically.

**Check after the fix.** The full-arm double replay differs in 0 of 1,700 games for I1T3 and 0 of 1,700 for I2T2.

**Effect on earlier results.** Only matchups with an unrevealed Zoroark and a Disguise or Illusion temporary were
affected, at about 1% of games. No earlier conclusion depends on it. The earlier choice-lock run's I1T3 and I2T2 rows
(−0.1 and +0.1) were this noise.

## 2. Powered Choice-lock test
**Setup**
- Pool: singles M-D, 34 × 50 games, CRN 1. Each arm is played with the model off and on, paired by seed.
- Opponents: `search-d1-allystay` with the model off. Bring scorer: `flat`.
- Wilson 95% CIs. on − off is clustered by opponent (t, df 33).
- In every arm the holder is brought in all 1,700 games, and the lineups are identical between off and on.

| arm | bring | holder leads | off | on | on − off |
|---|---|---|---|---|---|
| Takeout (b) | Scarf Quaquaval lead + Charizard + Mimikyu (forced) | 1700/1700 | 61.1 [58.8, 63.4] | 61.8 [59.4, 64.0] | +0.6 [−0.8, +2.1] |
| I1T1 | Scarf Staraptor + scorer's best 2 (mostly Mimikyu + Garchomp) | 10/1700 | 64.6 [62.3, 66.8] | 65.6 [63.4, 67.9] | **+1.1 [+0.3, +1.8]** |
| I1T5 | Scarf Garchomp + scorer's best 2 (mostly Mimikyu + Metagross) | 107/1700 | 80.8 [78.8, 82.6] | 82.1 [80.2, 83.9] | **+1.4 [+0.3, +2.4]** |
| I2T1 | Scarf Basculegion + scorer's best 2 (mostly Mimikyu + Dragonite) | 61/1700 | 81.5 [79.6, 83.2] | 81.8 [79.9, 83.5] | +0.3 [−0.4, +1.0] |
| I2T3 | Scarf Basculegion + scorer's best 2 (mostly Mimikyu + Garchomp) | 3/1700 | 76.2 [74.1, 78.1] | 76.6 [74.6, 78.6] | +0.5 [−0.6, +1.6] |
| **pooled, 5 arms** | | | | | **+0.8 [+0.3, +1.2]: pass** |

- **Significant drops:** none, so that condition passes too.
- **Decision:** both conditions hold, so as pre-registered, `CHOICE_LOCK_DEFAULT["singles"] = True`.
- **Doubles:** stays off (`CHOICE_LOCK_DEFAULT["doubles"] = False`). No matching doubles test has been run, and the
  earlier doubles check, where the holder was brought only when our scorer chose it, was neutral at +0.0 [−0.5, +0.5].

The holders mostly come in from the back rather than leading. So the effect comes from turns where a Scarf user that has
already locked faces a switch-in, or where it enters mid-game and picks its first move. This matches the turns read in the
earlier note, where switching out of a resisted lock was the typical change.

## 3. Exploratory: the forced holder vs our scorer's own pick (not pre-registered)
The off arms here and the earlier own-pick off arms use the same seeds. The own-pick runs predate the memo fix, which does
not affect these teams (none has a Zoroark). The table shows forced holder minus own pick, paired:

| team | forced holder − own pick |
|---|---|
| Takeout (b) | −13.8 [−21.7, −5.8] (known: `2026-12-15-takeout-bring.md`) |
| I1T1 (Staraptor) | −5.6 [−10.2, −1.1] |
| I1T5 (Garchomp) | **+6.4 [+2.0, +10.9]** |
| I2T1 (Basculegion) | **+5.1 [+0.6, +9.5]** |
| I2T3 (Basculegion) | **+6.2 [+0.9, +11.4]** |

- Our scorer brings Garchomp 38% of the time for I1T5, and Basculegion 0% and 12% for I2T1 and I2T3.
- Bringing them every game, with the scorer's best other two, is significantly better for these three teams.
- This was not pre-registered, and several contrasts were looked at. It points at the bring scorer undervaluing some Scarf
  revenge-killers.
- A pre-registered bring-scorer study would be the way to act on it. Nothing was changed.

## Caveats
- The test used forced brings. With our own bring, singles finalists seldom field these holders, so the default change
  matters most for teams that do bring a Choice user.
- Opponents played with the model off throughout. From now on, singles opponents on the default pilot also use the model,
  so comparisons with older singles numbers that used the default pilot as opponent are not exact.
- Old singles checkpoints and cached results won't carry over, because the bot changed (`policy_version`).
