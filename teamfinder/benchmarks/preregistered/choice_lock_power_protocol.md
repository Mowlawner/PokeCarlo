# Pre-registration: Choice-lock model, powered test with the Choice holder always brought. Written 2026-12-15 before any game

## Background
Follow-up to `results/2026-12-15-choice-lock.md`.
- That test failed: pooled +0.1 [−0.0, +0.2].
- It had little power, because our scorer seldom brings the finalists' Choice holders, so 5 of 12 arms never used the
  model.
- The one arm where it acted a lot, Takeout (b), gave +0.6 [−0.8, +2.1].

Since then, run-to-run nondeterminism with our own Mimikyu + Zoroark-H was fixed (commit 1f7ca5a, an `id()`-keyed damage
memo). All arms below play the fixed bot.

## Model
- The model is unchanged from `choice_lock_protocol.md`: `choice_lock`, fixed parameters LOCK_FOE_SWITCH 0.3,
  LOCK_WORST 0.5, LOCK_EXIT 0.35.
- Off arms run `choice_lock=False`, on arms `choice_lock=True`. Everything else is identical: search-d1 pilot,
  `ally_cost`, `ally_stay`, and the bring scorer in `flat` mode.

## Arms (forced brings that always contain the Choice holder)

| arm | team | bring |
|---|---|---|
| Takeout (b) | Island 2 Top 4 | forced lineup: Quaquaval (Choice Scarf) lead + Charizard + Mimikyu |
| I1T1 | Island 1 Top 1 (g2-91) | `force_include` Staraptor (Choice Scarf) |
| I1T5 | Island 1 Top 5 (g6-92) | `force_include` Garchomp (Choice Scarf) |
| I2T1 | Island 2 Top 1 (g6-36) | `force_include` Basculegion (Choice Scarf) |
| I2T3 | Island 2 Top 3 (g6-39) | `force_include` Basculegion (Choice Scarf) |

`force_include` (`ForcedSearch`) means the holder is always brought. Of the brings that contain it, our flat scorer picks
the one it values most, and it also picks the lead.

## Setup
- Pool: singles M-D (34 teams), 50 games per opponent, CRN 1. Each arm is played off and on, paired by seed.
- Opponents: `search-d1-allystay` with the model off (the default), the same in every arm.
- Size: 5 arms × 2 × 1,700 = 17,000 games.
- Run settings: nice 19, 2 concurrent battles.

## Pass rule
`choice_lock` becomes the singles default (`CHOICE_LOCK_DEFAULT["singles"] = True`) only if both conditions hold:
- **Pooled.** on − off over the 5 arms: per opponent, wins and games are summed over arms. The paired 95% CI is clustered
  by opponent (t, df 33), and its **lower bound must be > 0**.
- **No significant drop.** For every arm, the same CI's upper bound must be ≥ 0.

Doubles stays off whatever happens here. It changes only if a matching doubles test (a Choice holder always brought,
paired by seed, the same rule) passes. No doubles test is part of this protocol.

## Reported
- Win rates with Wilson CIs.
- Per-arm paired CIs.
- How often the holder leads, per arm.
- A sanity check that each arm's off and on runs brought the same lineups in every game, since the preview does not depend
  on the model.
