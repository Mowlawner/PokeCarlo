# Item 3: why the no-prior team loses Mega Tyranitar Sand, and what small changes do (2026-12-11)

Team: Search No Species Prior/Top 1 (g7-17), pilot `search-d1-allystay`, opponent `greedy` unless noted, CRN, Battle Lab copies. Harness: `scripts/experiments/item3.py`
(raw cells in `results/data/2026-12-11/item3.json`). Baseline reproduces the earlier merged cell (Sand 13.2% = 13.2%). Real lab: 5-25 (16.7%).

## What happens in Sand (16 logged games, 2 won)

- **Sand does override Charizard Y's sun, but it is not what loses the game.** Sun was overwritten within the same turn in 12 of 16 games: the opposing Mega Tyranitar Mega Evolves after ours
  (it is slower, so its Sand Stream resolves last), or our own Tyranitar switches in for a fainted Charizard. Timed Mega (`search-d1-mt`) gives the identical 13.2%.
- **The leads die on turn 2.** The bot leads Mimikyu + Charizard in 14 of 16 games. Charizard is 4x weak to Rock and the opposing lead (Mega Tyranitar + Sneasler) spreads Rock Slide:
  Charizard faints on turn 2 in 8/16 games (10 of its KOs are Rock Slide), Mimikyu by turn 2 in 11/16 (9 KOs are Sneasler's Dire Claw once Rock Slide has popped Disguise). Then Empoleon dies to
  Excadrill's High Horsepower (11) and Tyranitar to Close Combat (12).
- **Why the scorer leads Charizard:** the lead value takes the best member of the pair per foe, so a member that is 4x weak to a likely lead is never charged for it. Also, the preview matchup
  treats Mimikyu as untouchable (incoming damage 0.00 against every foe, `_best_frac` skips intact Disguise), which makes it the anchor of every lead.

## Changes tried (each a flag on the policy, all off by default; 400 games per Sand cell)

| change | Sand | all 12 lab cells (300 games), mean | verdict |
|---|---|---|---|
| base | 13.2 | 76.3 | |
| `mamo`: Mamoswine replaces Empoleon in the bring (the forced test you asked for) | 20.8 (+7.6) | 76.7 (+0.4) | helps Sand +7.6, Volcarona Glimmora +11, Staraptor Raichu +7, Gengar Perish +8; hurts Tailroom -15, Golisopod Raichu -8. Mean unchanged: a swap, not a fix |
| `lead-ty`: Charizard kept out of the lead (Mimikyu + Tyranitar lead) | **35.0 (+21.8)** | 74.5 (-1.8) | best on Sand, but -18 on Archaludon Rain and -21 on Gengar Perish: forcing is too blunt |
| `frag100` (new): lead pair penalty = lead-weighted damage above half HP that each lead member is expected to take (`lead_fragility`) | 20.0 (+6.8) | 81.8 (+5.5) | gains Snow +24, Gengar +21, Charizard Tailwind +10, Raichu Salamence +7; loses Blastoise Salamence -12 |
| `frag200`, `frag400`, `frag800` | 20.8, 21.2, 21.0 | frag200 81.7 | saturates: same as `frag100` |
| `dis50` / `dis100` (Disguise share in the preview matchup, `disguise_preview`) | 13.2 / 16.2 | not scanned | no effect at 0.5, small at 1.0 |
| `punish3` / `punish0` (`bring_punish`: the Competitive/Intimidate bring bonus 0.6 -> 0.3 / 0) | 13.5 / 13.5 | not scanned | does not bring Mamoswine in Sand; the three-slot core and the synergy term decide |
| `mt` (timed Mega) | 13.2 | | no change |

`frag100` was chosen from these on the 12 lab cells it was then scored on, so its +5.5 is optimistic. Cross-checks (mean paired difference over opponents; the interval is the spread across
opponents, so it says how well the effect transfers, not game noise):

| check | base | frag100 | diff |
|---|---|---|---|
| Top 1, lab, opponent `search-d1` (200 games) | 65.1 | 69.2 | +4.0 [-1.4, +9.4] |
| Top 2, lab, greedy | 72.0 | 75.8 | +3.8 [-2.2, +9.8] |
| Top 3, lab, greedy | 78.0 | 82.4 | +4.4 [-1.2, +10.0] |
| Top 1, M-D smoke pool (not used to choose it) | 88.7 | 87.9 | -0.8 [-3.5, +1.9] |
| Sand (fixture), lab | 72.6 | 72.1 | -0.5 [-3.3, +2.3] |
| Pest Control, lab | 64.6 | 60.7 | -3.9 [-9.5, +1.7] |

Honest reading: `frag100` is consistently positive on the three no-prior teams on the lab opponents (+4 to +5.5), but no interval excludes 0, it does nothing on the M-D pool, and it is flat or negative on the
two fixtures. **I did not make it the default.** On Sand itself the small changes get about 20%, the real lab's own result for this team (16.7%) is lower than that, and only forcing the lead away from Charizard
reaches 35%; a small general fix for this cell was not found. Candidate next step if you want one: make the lead scorer compare lead pairs by simulated turn-1/2 exchanges (the `regret` machinery) rather than a
best-member max.

## Volcarona Glimmora: real 30-0 vs our 57-79 (`scripts/experiments/item3_volcarona.py`, pilot vs a forced `search-d1` opponent, 300 games)

The real lab plays fixed lineups (from `benchmarks/lab_lineups.json`: Volcarona brought 100/100, led 67/100) and Volcarona is 4x weak to Rock, which our Tyranitar's Rock Slide spreads. Test: force our opponent to those lineups.

| opponent preview | our win rate |
|---|---|
| free (`search-d1`) | 56.7 |
| lab A: Salamence + Volcarona lead, Basculegion/Glimmora back | 66.7 |
| lab B: Volcarona + Rillaboom lead | 64.0 |
| lab C: Basculegion + Rillaboom lead, Volcarona back | 36.7 |
| no Volcarona brought | 37.3 |

The free opponent already leads Volcarona in 37 of 40 games (with Glimmora 32, Rillaboom 5), so the lab's lead is not new; its lineups are worth +7 to +10 points for us, not +43. The cell still depends on Volcarona being on the field (without
it we win 37%). **Most of the gap is unexplained**: the lab AI's in-battle play (it likely does not protect Volcarona or switch it out of Rock Slide) and the guessed spreads of this opponent are the remaining candidates, neither testable
without the lab's battle logs. Real cell n=30, Wilson [89, 100].

## Code changes (all default off, tests pass: robust preview, Disguise, lab lineup, Mega timing, tags)
`GreedyPolicy(disguise_preview=0.0, lead_fragility=0.0, bring_punish=None)`; `lead.bring_extra(..., punish_w)`.
