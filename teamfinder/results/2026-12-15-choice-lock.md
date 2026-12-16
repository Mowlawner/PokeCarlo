# Choice-lock model: the singles default is unchanged, and doubles is neutral (2026-12-15)

- Protocol: `benchmarks/preregistered/choice_lock_protocol.md`, committed and pushed (aa4d34b) before any game.
- Script: `scripts/experiments/choice_lock.py` (`singles`, `doubles`, `log`, `analyse`) and
  `choice_lock_turns.py`.
- Data: `results/data/2026-12-15/choice-lock*`.

## Summary
- **Bring-scorer revert (done first, at the user's request).** The singles default is back to `flat`.
  - `ko` passed only a "doesn't drop" rule. It was neutral on average and cost Takeout 2.7 points, so it is opt-in
    again (`search-d1-allystay-ko`).
  - The Flip Turn fix for a last Pokémon stays.
- **The model.** A Choice holder's move is now priced as a commitment. Each move is charged next turn's lock regret,
  against the current foe and its likely switch-ins, capped at the cost of switching out. When already locked:
  - staying carries the same charge;
  - switching is compared against the locked move's damage, not the user's best move.
- **Singles: fail, default stays off.** Pooled over the 12 arms, on − off = **+0.1 [−0.0, +0.2]**. The rule needed a
  lower bound above 0. No arm drops significantly.
- **Doubles check: neutral.** Over 8 Choice teams, on − off = **+0.0 [−0.5, +0.5]**, with no team significantly
  changed. The doubles default stays off.
- **Why so small.** The singles finalists' Choice holders are mostly members our scorer never brings: Staraptor 0%,
  Basculegion 0% and 12%, Quaquaval 0%. In 5 of the 12 arms the model never acts, and the games are identical. Forced
  arm (b), with a Scarf Quaquaval lead, is the only arm that exercises it heavily: **+0.6 [−0.8, +2.1]**.
- **Read turns.** In 204 logged (b) games, our actions differ in 26. Of those, 4 losses became wins, no win became a
  loss, and 22 kept their result. The changed turns are the intended ones, mostly switching out of a lock that a new foe
  resists.
- The model stays available as `search-d1-allystay-choice` (and `-nochoice`), with `CHOICE_LOCK_DEFAULT` off in both
  formats.

## Singles test
Setup: singles M-D pool, 34 × 50 games, CRN 1, the same seeds as the 2026-12-15 runs. Opponents play
`search-d1-allystay` with the model off, and the bring scorer is `flat`. Wilson 95% CIs. on − off is paired and the CI
is clustered by opponent (t, df 33).

| arm | Choice holder | off | on | on − off |
|---|---|---|---|---|
| Takeout (d) Zard + Mimikyu + Sneasler | none on field | 77.4 [75.4, 79.3] | 77.4 | 0 (identical) |
| I1T1 | Scarf Staraptor (brought 0%) | 70.2 [68.0, 72.4] | 70.2 | 0 (identical) |
| I1T2 | none | 72.7 [70.5, 74.8] | 72.7 | 0 (identical) |
| I1T3 | none | 61.6 [59.3, 63.9] | 61.5 | −0.1 [−0.2, +0.1] (noise, see below) |
| I1T4 | none | 66.1 [63.8, 68.3] | 66.1 | 0 (identical) |
| I1T5 | Scarf Garchomp (38%) | 74.4 [72.2, 76.4] | 74.6 | +0.2 [−0.4, +0.8] |
| I2T1 | Scarf Basculegion (0%) | 76.4 [74.3, 78.4] | 76.5 | +0.1 [−0.1, +0.2] |
| I2T2 | none | 64.9 [62.6, 67.2] | 65.0 | +0.1 [−0.1, +0.2] (noise, see below) |
| I2T3 | Scarf Basculegion (12%) | 70.0 [67.8, 72.1] | 70.1 | +0.1 [−0.2, +0.4] |
| Takeout (own pick) | Scarf Quaquaval (0%) | 74.9 [72.8, 76.9] | 74.9 | 0 (identical) |
| I2T5 | none | 71.4 [69.2, 73.5] | 71.4 | 0 (identical) |
| **Takeout (b)** Scarf Quaquaval lead + Zard + Mimikyu | forced | 61.1 [58.8, 63.4] | 61.8 [59.4, 64.0] | **+0.6 [−0.8, +2.1]** |
| **pooled, 12 arms** | | | | **+0.1 [−0.0, +0.2]: FAIL** (lower bound must be > 0) |
| pooled, the 6 arms that differ (secondary) | | | | +0.2 [−0.1, +0.4] |

Bring rates in the table are from `results/2026-12-14-singles-bring.md`.

**Sanity checks**
- The two arms checked first, (d) and I1T2, were identical with the model off and on, as the protocol requires.
- Every off arm except I1T3 and I2T2 reproduced the 2026-12-15 run exactly, game for game.
- I1T3 and I2T2 have no Choice item, yet differ by one game between off and on, and their off arms differ slightly from
  the earlier run (61.6 vs 61.5, 64.9 vs 65.1).
  - Both teams carry our own Zoroark-Hisui. Illusion handling is the likely source of this run-to-run nondeterminism.
  - It predates this change, and the paired CIs absorb it. It is noted as a follow-up.

**Decision.** The pooled condition fails, so as pre-registered, **the singles default stays off**.

## Doubles check
Setup: pkmn M-C pool, 180 × 4 games, CRN 1. Our pilot is `search-d1-allystay` with its own bring, and opponents play
with the model off. The CI is clustered by opponent (df 179).

| team (Scarf user) | off | on | on − off |
|---|---|---|---|
| No Species Prior Top 1 (Zoroark-H) | 64.0 [60.5, 67.5] | 64.0 | +0.0 [−1.2, +1.2] |
| Normal 2 (Zoroark-H) | 54.7 [51.1, 58.3] | 54.9 | +0.1 [−1.0, +1.3] |
| MD Screen Top 1 (Politoed) | 67.8 [64.3, 71.1] | 67.4 | −0.4 [−2.3, +1.5] |
| MD Anti25 Top 1 (Annihilape) | 63.6 [60.0, 67.0] | 63.9 | +0.3 [−1.6, +2.1] |
| MD Diverse Top 9 (Flapple) | 56.0 [52.3, 59.6] | 56.0 | +0.0 [−0.4, +0.4] |
| MD Diverse Top 7 (Garchomp) | 62.1 [58.5, 65.6] | 62.4 | +0.3 [−0.9, +1.4] |
| Off-meta Top 1 (Sinistcha-Masterpiece) | 43.8 [40.2, 47.4] | 44.0 | +0.3 [−0.7, +1.2] |
| No Prior Long 1b (Annihilape) | 75.3 [72.0, 78.3] | 75.0 | −0.3 [−2.2, +1.7] |
| **pooled** | | | **+0.0 [−0.5, +0.5]** |

There is no gain and no significant drop. The doubles default stays off, and there is no caveat on singles.

## Reading: what the model changes (Takeout (b), 204 logged games, same seeds)
- **Scale.** Our actions differ in 26 of 204 games (`choice-lock-turns.txt`). Of those, 4 losses became wins, no win
  became a loss, and 22 kept their result. In 12 of the 26, the first different action is a switch out of a lock.
- **Overall.** This sample went 61.3% off and 63.2% on. The full 1,700-game arm puts the effect at +0.6 [−0.8, +2.1].

Typical turns:
- **Locked into a resisted move after a KO (sound fix).** Scarf Quaquaval KOs Snorlax with Close Combat, and Victreebel
  comes in.
  - Off: the bot clicks Close Combat again (resisted, 63/100 left), and Giga Drain KOs Quaquaval.
  - On: it switches to Mimikyu.
  - Lucario after Ice Spinner (resisted) and Swampert after Ice Spinner on Dragonite are the same pattern. With the model
    on, the bot goes to Charizard instead of chipping while taking an Aura Sphere or Earthquake.
- **Commitment at the first move.** Several turn-1 differences are Aqua Step vs Close Combat or Ice Spinner. The bot
  now prefers the move that is better against the foe's bench, not only the active foe. For example, it picks Close
  Combat over Aqua Step on turn 1 against a team holding Archaludon, Baxcalibur and Golisopod.
- **Debatable.** Against Greninja, the off arm used Aqua Step twice into a resist and still won. The on arm switched to
  Mimikyu on turn 3 and also won. Flip Turn is now chosen a little more often while a teammate is left, because pivots
  carry no lock charge.

No clear new misplays caused by the model were found in the 26 games.

## Caveats
- **Power.** In singles the model only acts when a Choice holder is on the field, and our scorer seldom brings the
  finalists' Choice holders. A real effect of about +0.5 to +1 point on games with a Choice lead is consistent with the
  data, but the pre-registered pooled rule could not detect it.
- **Opponents.** Opponents played with the model off throughout.
- **Parameters.** These were fixed in advance, including LOCK_FOE_SWITCH 0.3, LOCK_WORST 0.5 and LOCK_EXIT 0.35, and
  were not tuned.

## Not changed
- `CHOICE_LOCK_DEFAULT` stays off in both formats.
- `PREVIEW_SPEED_DEFAULT` is `flat` in both formats (the revert).
- No team changes.

**Update (later on 2026-12-15).** A powered follow-up, with the Choice holder always brought, passed (+0.8 [+0.3, +1.2]), and
`choice_lock` is now the singles default: `results/2026-12-15-choice-lock-power.md`. The I1T3 / I2T2 noise above was an
`id()`-keyed damage memo, fixed in the same note.
