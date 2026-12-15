# Pre-registration: singles entry-hazard model on vs off, written 2026-12-14 before any validation game

Branch `feature/singles-hazards` (off `feature/pkmn-teams-opponents` at 131c745). Scope: singles only; nothing here touches doubles bring/lead scoring or the Phantom Force / Glaive Rush / Rage Fist / Contrary modelling.

## What changed (all behind an option; the default is the bot as it was)
`GreedyPolicy(hazards=...)`, singles only, doubles code paths untouched:
- `"none"`: hazards are ignored (no setter or remover value, no entry cost in switch decisions, no hazard term in the lead scorer).
- `"basic"` (**default, unchanged behaviour**): `bot/hazards.py` as committed on 2026-12-10.
- `"full"`: the audited model, fixing seven gaps found by test (`tests/test_hazards_audit.py`): (1) the switch-in's entry chip is applied to its HP before the foe's hit is computed (KO term); (2) a switch-in the chip alone would faint is rated unplayable; (3) Defog and Tidy Up also clear the hazards we laid on the foe's side, Court Change swaps the sides; (4) Rapid Spin does nothing into a Ghost-type; (5) setters into an active Magic Bounce are a loss; (6) a grounded Poison-type switch-in absorbs Toxic Spikes (small credit); (7) the value of a setter follows the typing / Heavy-Duty Boots of the foe's bench instead of one flat number.
Policies: `search-d1-allystay-hznone`, `search-d1-allystay` (basic), `search-d1-allystay-hzfull`. In singles the search policy plays the greedy singles path.
Already fine (documented by tests, not changed): setters are valued by the foes still to come and capped by layers; removal is valued by our bench; the entry cost enters switch decisions and the lead weighting.
Not modelled in any arm (stated, not tested): hazard chip on the foe's switch-ins inside our KO calculation, foes' hazard removal inside setter values, Clear Amulet / Sticky Web interactions beyond the flat Speed charge.
Also in this branch: fixes for the two rare stalls (Tailwind `side_end` KeyError; unmatched team-preview entry in poke-env's `showteam` handler), with regression tests; the cause of the unmatched entry is not known and the fix tolerates it and records it in `battle.SHOWTEAM_MISMATCHES`.

## Validation
- **Pool:** the frozen pkmn singles M-D pool (`benchmarks/pkmn_teams/pools.json`; all 34 unique legal BSS teams of M-A..M-C, played under M-D rules). **Opponents: strong** (`search-d1-allystay`, basic hazards, the same in every arm).
- **Teams (10):** the singles finalists in `my_teams.txt` under `Search Singles`: Island 1 Top 1-5 and Island 2 Top 1-5, including the Takeout team (Island 2 Top 4).
- **Arms:** pilot `none` vs `full` (**primary**); `basic` (the current default) is a reference arm played the same way.
- **Games:** `singles-md`, CRN 1 and CRN 2 (paired by seed: same dice per team and game index in every arm), 20 games per opponent per seed, i.e. 1,360 games per team per arm; 40,800 games in all. Nice 19, 2 workers.
- **Statistic:** per team and opponent, win rate (full) minus win rate (none), averaged over the two seeds. Pooled mean over teams and opponents; 95% CI by bootstrap over the 34 opponents (10,000 resamples of opponents, all teams together; per-team CIs the same way). Opponents are the unit because games within an opponent share the matchup.
- **Pass rule (primary):** the pooled full-minus-none CI is above 0 **and** no team's CI is below 0. Not passed means: no default change.
- **Default rule:** the default changes from `basic` to `full` only if the primary passes **and** the pooled full-minus-basic CI is not below 0 and no team's full-minus-basic CI is below 0. If `full` passes against `none` but not against `basic`, the default stays `basic` and the result is reported as such. If `none` beats `basic`, nothing is changed either way but it is reported prominently.
- **Selection optimism:** the ten teams were chosen by searches that played with the `basic` model on a different 19-opponent pool; if anything that favours `basic`/`full` over `none`. Stated, not corrected.
- **Reported:** per-team win rates for the three arms with Wilson CIs over games, paired differences with the opponent-bootstrap CIs, and how often each model actually used a hazard move or a removal move (from the games' move logs of one extra 20-game-per-opponent run for the Takeout team) so a pass is not read as hazards doing nothing.
