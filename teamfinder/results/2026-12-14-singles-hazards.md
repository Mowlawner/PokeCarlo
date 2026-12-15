# Singles entry hazards: audit, fixes, validation, and the two stalls (2026-12-14)

Branch `feature/singles-hazards` (off `feature/pkmn-teams-opponents` at 131c745), not merged. Protocol committed before any validation game: `benchmarks/preregistered/singles_hazards_protocol.md`.
Scripts: `hazards_validation.py`, `hazards_usage.py`. Data: `results/data/2026-12-14/hazards-*`. Nice 19, 2 workers. Doubles bring/lead scoring and the Phantom Force / Glaive Rush / Rage Fist / Contrary modelling were not touched.

## 1. What the singles bot already did (bot/hazards.py, from 2026-12-10, documented here by tests)
- **Sets hazards:** Stealth Rock, Spikes, Toxic Spikes and Sticky Web are scored by the foes still to come (capped at the layer limit, -0.2 once maxed) and discounted by the danger of staying in.
- **Values them in switch decisions:** `_switch_value` charges the switch-in's entry cost (Stealth Rock by type, Spikes for grounded mons, Toxic Spikes, Sticky Web, Heavy-Duty Boots and Magic Guard honoured).
- **Removal:** Rapid Spin, Mortal Spin, Defog, Court Change and Tidy Up are valued by what our bench would have paid.
- The lead scorer gives hazard setters a small bonus and weights foe leads that carry hazard moves.

## 2. Gaps found, each with a failing-then-passing test (`tests/test_hazards_audit.py`)
| # | Gap | Fix (`hazards="full"`) |
|---|---|---|
| 1 | The entry chip is a flat cost; the foe's hit is computed on the switch-in's HP before the chip, so a mon the hazards leave in KO range is not seen as KO'd | the hit is computed on the HP left after the chip (e.g. Garchomp at 75% vs Kingambit: KO chance 0 -> 56% after Spikes x3) |
| 2 | A switch-in the chip alone would faint costs only the HP it had | rated unplayable (<= -1) |
| 3 | Defog / Tidy Up also clear the hazards we laid on the foe's side; Court Change swaps the sides, and with hazards only on their side it hands them to us. Basic valued all three as pure removal of ours | both sides counted; Court Change valued as the swap |
| 4 | Rapid Spin into a Ghost-type removes nothing | value 0 (Mortal Spin, Poison-type, still works) |
| 5 | Setting hazards into an active Magic Bounce foe was valued as a gain | a loss (-0.3) |
| 6 | A grounded Poison-type switch-in absorbs Toxic Spikes; basic never credited it | small credit |
| 7 | Setter value was one flat number per switch-in | follows the foe bench's typing and Heavy-Duty Boots (Charizards pay more than twice a Kingambit's cost; boots: 0) |
Not modelled in any arm: the chip on the foe's own switch-ins inside our KO calculation, and foes' hazard removal inside our setter values.

## 3. Validation (pre-registered): `none` vs `full`, with `basic` (the previous default) as a reference
10 singles finalists (Island 1 and 2 Top 1-5, including the Takeout team = Island 2 Top 4) x 3 arms x 2 CRN seeds x 34 opponents (the pkmn singles M-D pool) x 20 games = 40,800 games, strong opponents (basic model, the same in every arm). Win rate % per team, paired difference in points with an opponent-bootstrap 95% CI:

| Team | none | basic | full | full - none | full - basic |
|---|---|---|---|---|---|
| Island 1 Top 1 | 70.5 | 70.4 | 70.4 | -0.15 [-0.74, +0.44] | 0.00 |
| Island 1 Top 2 | 73.2 | 73.7 | 73.7 | +0.44 [-0.07, +1.03] | 0.00 |
| Island 1 Top 3 | 60.4 | 60.7 | 60.7 | +0.22 [-0.44, +0.96] | 0.00 |
| Island 1 Top 4 | 66.9 | 66.8 | 66.8 | -0.15 [-0.66, +0.37] | 0.00 |
| Island 1 Top 5 | 74.4 | 74.4 | 74.4 | 0.00 [-0.59, +0.59] | 0.00 |
| Island 2 Top 1 | 73.9 | 73.9 | 73.9 | 0.00 [-0.22, +0.22] | 0.00 |
| Island 2 Top 2 | 65.1 | 65.4 | 65.4 | +0.29 [-0.15, +0.88] | 0.00 |
| Island 2 Top 3 | 70.9 | 71.2 | 71.2 | +0.29 [0.00, +0.66] | 0.00 |
| **Island 2 Top 4 (Takeout)** | 76.0 | 76.3 | 76.4 | +0.37 [-0.07, +0.96] | +0.07 [0.00, +0.22] |
| Island 2 Top 5 | 69.6 | 69.9 | 69.9 | +0.22 [-0.22, +0.81] | 0.00 |
| **Pooled** | | | | **+0.15 [+0.02, +0.30]** | **+0.01 [-0.04, +0.07]** |

- **Primary rule (pooled full - none CI above 0, no team below 0): met**, by the thinnest margin (lower bound +0.02). `basic` - `none` is +0.15 [+0.01, +0.30], the same.
- **Default rule (primary met, pooled full - basic CI not entirely below 0, no team's CI below 0): met, so the default changes from `basic` to `full`.** `full` is not shown to beat `basic` (+0.01 [-0.04, +0.07]); the change is made because the rule said so and because `full` fixes seven tested bugs without a measured cost.
- **How big this is:** about +0.15 points. The finalists were searched without hazards in view and seven of the ten carry no setter or remover at all (the Takeout team has none); the other three carry one hazard move each. In a 136-game-per-arm usage check on those three (`hazards_usage.py`), the bot laid hazards in 0.00 to 0.07 games per game and removed none; switches per game were 2.5-3.3 in every arm. So the +0.15 comes mostly from switch decisions against the hazards the *opponents* lay (27 of the 34 pool teams run a setter), not from our own hazard play. Whether hazards would matter more for teams built around them is not tested; the search has never been given a reason to build such a team.
- **Selection optimism:** the finalists were selected with the `basic` model; if anything that favours `basic`/`full` over `none`.
- Default change: `GreedyPolicy(hazards="full")` (singles only; doubles code is unchanged). `search-d1-allystay` is now `full`; `search-d1-allystay-hzbasic` reproduces the old default and `-hznone` switches the model off. The validation and usage scripts use `-hzbasic` as the opponent so that the committed run reproduces.

## 4. The two stalls (tests/test_battle_stalls.py)
- **Tailwind `side_end` KeyError (4 in 1.2M): fixed.** poke-env pops a side condition it never saw start; `install_safe_side_end` makes an unseen ending a no-op (installed per battle in `PolicyPlayer._create_battle`). Test: the unpatched battle raises KeyError, the patched one ignores it and still ends a seen Tailwind or Stealth Rock.
- **`showteam` IndexError (6 in 1.2M): mitigated, cause not found.** The handler picks the sheet entry for each preview Pokemon with `[...][0]` and dies when none matches. I checked that every one of the 416 species in the M-D dex matches its own preview details, so naming is not the cause, and there are no failing logs on this machine. `unmatched_preview` takes any preview entry without a sheet entry out of the list while poke-env's handler runs and puts it back after; every case is appended to `battle.SHOWTEAM_MISMATCHES` with the preview details and the sheet's names, so the next occurrence names the cause. Tests cover the helper and show that the handler's expression raises on such an entry; the end-to-end stall itself could not be reproduced here, so the fix is verified at the helper level only.

Full test suite: 380 passed. README "Known issues" updated.
