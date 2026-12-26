# Real Battle Lab vs our copy: Anti25 Top 2 Repaired and Top 7 Glimmora

Real lab (user, 1200 games each, 100 per opponent): Anti25 Top 2 Repaired 544-645-11 (45.3%), Top 7 Glimmora 732-468
(61.0%). Our copy (search-d1 pilot, 400 games per opponent, CRN 1, open sheets): vs greedy 84.0 / 83.4, vs search-d1
73.1 / 70.1 (robust mean/min 78.6/73.1 and 76.7/70.1). **The order flipped and the copy overrates both, Anti25 far more.**
Numbers are in `benchmarks/battle_lab_results.json`; `python -m teamfinder calibrate <eval --json files>` regenerates the tables.
Files: `data/runs/calib_greedy.json`, `calib_search-d1.json` (not committed), logs in `data/runs/lab-logs/`.

## Calibration table (copy vs real; copy = search-d1 pilot against search-d1 / greedy)

| opponent | spreads | Anti25 real | Anti25 copy d1 / g | Glimmora real | Glimmora copy d1 / g |
|---|---|---|---|---|---|
| Charizard Tailwind | guessed | 53 | 63 / 82 | 56 | 70 / 93 |
| Raichu Salamence | guessed | 16 | **59 / 84** | 49 | 61 / 81 |
| Archaludon Rain | guessed | 17 | **96 / 97** | 63 | 89 / 90 |
| Staraptor Raichu | guessed | 12 | **62 / 69** | 41 | 30 / 56 |
| Volcarona Glimmora | guessed | 63 | 92 / 96 | 85 | 68 / 95 |
| Sand | guessed | 25 | 42 / 58 | 70 | 90 / 95 |
| Gengar Perish ("Gengar Rain") | guessed | 73 | 86 / 95 | 75 | 60 / 79 |
| Blastoise Salamence | **exact** | 49 | 77 / 71 | 57 | 80 / 92 |
| Golisopod Raichu | guessed | 77 | 87 / 98 | 84 | 96 / 98 |
| Sun TR | **exact** | 66 (first read 82) | 98 / 100 | 82 | 70 / 78 |
| Tailroom | guessed | 36 | 70 / 72 | 36 | 57 / 68 |
| Snow | guessed | 57 | 47 / 85 | 34 | 68 / 73 |
| **mean** | | **45.3** | **73.1 / 84.0** | **61.0** | **70.1 / 83.4** |

Real cells have sd about 5 points (100 games), copy cells about 2.5 (400 games). Mean gap (copy minus real): Anti25 +27.8
(d1) / +38.7 (greedy); Glimmora +9.1 / +22.4. Our bots are weaker than the lab's AI, so every cell is too high; the useful
signal is where a team departs from its own mean gap (z* in `calibrate`).

## Where they disagree most

- Anti25, search-d1 copy: Archaludon Rain (copy 96, real 17: gap +79), Staraptor Raichu (+50), Raichu Salamence (+43),
  Tailroom (+34), Sun TR (+32). Its Snow cell goes the other way (copy 47, real 57).
- Glimmora: Snow (+34), Archaludon Rain (+26), Blastoise Salamence (+23); the copy underrates Volcarona Glimmora (-16),
  Gengar (-14), Sun TR (-12), Staraptor Raichu (-11).
- Sand: Anti25 real 25 vs copy 42 (+17), Glimmora real 70 vs copy 90 (+20); the copy ranks Sand as Anti25's hardest cell and
  the real lab agrees (25), so Sand is one of the cells the copy gets about right.

## Causes (all hypotheses; evidence given)

1. **Type exposure to Electric explains why Anti25 specifically falls so far** (strongest, supported by composition, not tested).
   Anti25 has two members weak to Electric (Aerodactyl, Samurott-Hisui), two resisting it (Drampa, Kommo-o), and no immunity.
   Top 7 Glimmora has Mudsdale and Garchomp (immune), Rillaboom (resists). The three worst Anti25 cells are the Electric
   attackers: Mega Raichu Y (Showdown data: Electric, SpA 160, **No Guard**, so Zap Cannon never misses) in Raichu Salamence
   and Staraptor Raichu, and Archaludon's Electro Shot with rain. Glimmora real is 49/41/63 on the same cells, 25-40 points higher.
2. **Our opponent bots play these teams worse than the lab's AI** (consistent with everything, the cause I'd weigh most
   for the overall level). Evidence from 60 logged games (search-d1 vs search-d1, 6 per cell, seed 33): against Anti25 our bot
   leads Raichu in only 2 of 6 games in Raichu Salamence (vs 5 of 6 against Glimmora), uses Zap Cannon 3 times in those 6 games,
   and **never brings Archaludon in 6/6 Archaludon Rain games** (it brings Golisopod, Politoed, Grimmsnarl, Charizard), so
   Electro Shot never appears. The bring-4/lead logic we have scores matchups by coverage; the lab AI's choice is
   unknown and may keep its signature members in. Against greedy (weaker still) the gap is 10 points larger.
3. **Guessed spreads (60 of 72 opponent sets) matter less than the above.** On the two exact sheets (Blastoise Salamence,
   Sun TR) the Anti25 gap is +28 and +32 (d1), the same as its +28 average over all 12 cells, and Sun TR is exact while the
   copy still gives Anti25 98 vs real 66. For Glimmora the exact cells are +23 and -12 against a +9 mean. With 2 exact cells
   per team this is anecdote, but spreads do not explain the largest gaps.
4. **Mechanics.** Sharpness, Scope Lens, Toxic Debris and Cloud Nine are Showdown's own implementations, and `calc-check`
   matches Showdown roll for roll, so a mismatch with the game would be a Showdown (Champions mod) difference, which this
   project cannot check without in-game rolls. In the logs Toxic Debris fired (opposing Milotic and Rillaboom came in poisoned) and rain was up from Politoed's switch-in
   before Drampa (Cloud Nine) arrived on turn 3 of the first Archaludon Rain game; I did not check what happened to the weather
   after that, so Cloud Nine against Drizzle stays unverified. One logged real game of Anti25 vs Archaludon Rain (weather after
   Drizzle and Cloud Nine switch-in) would settle it. Raichu Mega Y's No Guard is in Showdown's data; whether the real game
   matches is untested.
5. **Variance in the real lab.** 100 games per cell is sd 5; none of the 20-80 point gaps is noise. Sun TR 82 to 66 in the
   real lab (two readings) is itself a 16-point swing for one team and suggests the AI is not a fixed policy.

## Consequences

- `calibrate` flags 10 of 12 cells as suspect for at least one of the two teams, which says cell-level trust is low: use the
  copy for ranking within a family and for finding obviously bad teams, not for predicting the lab.
- Rank depends on the suspect cells for both: dropping them moves Anti25 from 1 to 2 and Glimmora 2 to 1 (73.1 to 56.1 vs 70.1
  to 73.6), so any finalist list needs the real-lab check before it is trusted.
- Only three full real-lab runs exist (Search/Top 1 30.9%, Anti25 45.3%, Glimmora 61.0%). Full real runs of Sand, Pest Control
  and Top 7 (Sneasler) would turn this into five or six calibration points.

## Engineering checks (item 4)

- **Sharded search:** `search --island I/N` + `search-merge`, checkpoint after every generation (README, "Search islands").
- **Rerun replays cached games:** tiny search run twice with the same `--run-dir`: second run restored the checkpoint, played 0
  new search games and 0 new held-out games, finalists and held-out rates identical. A run killed after generation 2 of 4
  resumed at generation 3 and finished (resume is statistically equivalent, not bit-identical).
- **Clean clone** (fresh directory, `gh repo clone` of the branch, own venv): see `2026-12-10-clean-clone-check.md`.
