# Species prior experiments and off-meta mono-Grass (2026-12-11)

All runs: population 48, 8 generations, 54,144 search games each, held-out seed 9001 (150 opponents x 2 games, pilot `greedy`), 95% Wilson CIs.
Sand 66.7% [61.2, 71.8] and Pest Control 58.7% [53.0, 64.1] on this pool. No top-10 exclusion or Mega minimum in the two prior runs.

## No species prior vs usage prior (equal budget)

`configs/no_species_prior.toml`: every legal species equally likely (`species_prior = "even"`), zero-usage species included, sets from Showdown's Champions
random-battle sets, set-sanity on. `configs/usage_prior.toml`: same but usage-weighted.

| search | held-out, top finalists | Battle Lab robust (mean/min) | M-D smoke pool robust (reported only) |
| --- | --- | --- | --- |
| No prior Top 3 (g8-4) | 85.7% | **83.7 / 77.8** | 94.3 / 92.2 |
| No prior Top 1 (g7-17) | **91.0%** [87.2, 93.7] | 83.4 / 78.2 | 94.0 / 92.2 |
| No prior Top 2 (g8-79) | 84.7% | 82.0 / 75.5 | 92.2 / 88.2 |
| Usage Top 3 (g8-47) | 85.3% | 77.8 / 70.9 | 73.9 / 61.6 |
| Usage Top 1 (g4-52) | 78.7% | 77.2 / 70.2 | 77.6 / 70.3 |
| Usage Top 2 (g7-41) | 77.3% | 75.4 / 67.2 | 80.9 / 72.7 |
| No prior Top 5 / Top 4 | 79.3 / 78.7% | 67.4 / 65.7 | 75.7 (Top 5), 86.8 (Top 4) |

(Robust pilot `search-d1-allystay` against greedy and `search-d1`; 400 games per cell, CRN; the Battle Lab and smoke-pool cells are separate from the search's pool.)

- **Rediscovers the meta?** No: the no-prior run's winners are not the usual meta. Its best three share one core: Tyranitar, Mimikyu, Zoroark-Hisui, Mamoswine,
  Empoleon, Charizard (Mega). The usage-prior run converged on Garchomp, Mimikyu, Kingambit, Dragonite (Mega), Sneasler, Basculegion. Mimikyu is in both.
- **Anything new scoring well?** Yes. The no-prior core beats the usage-prior teams on the Battle Lab robust score (83.7 vs 77.8) and every member pulls weight
  in the ablation (Tyranitar +19.0 [+13.2, +24.8], Mimikyu +26.0 [+19.3, +32.7], Zoroark-Hisui +8.3 [+2.8, +13.9], Mamoswine +9.7, Empoleon +10.0, Charizard +14.7).
- **Bot-exploit check.** Held-out vs greedy-argmax / switchy variants stays at 81-91%; against `search-d1` on the Battle Lab it drops to 76-78%, not to chance.
  Zoroark-Hisui's Illusion and Mimikyu's Disguise are the two things a shallow bot is most likely to misread, and I have not read the logs for those turns,
  so treat the very high numbers as "strong against these bots", not as real-game strength. The `search-d1` opponent lowers them by 6-11 points.
- Selection note: finalists were selected on the search's own opponents; the held-out pool was used for ranking within each run (best of 5).
- The eight teams are in `my_teams.txt` under `Search No Species Prior` and `Search Usage Prior` (held-out rates in the names).

## Off-meta mono-Grass (extra island) vs the first mono-Grass run

`configs/mono_grass_offmeta.toml`: zero-usage Grass species get random-battle sets and an even species prior within Grass.

| | first run (3 islands) | off-meta island |
| --- | --- | --- |
| best held-out | 39.7% [34.3, 45.3] | 41.0% [35.6, 46.6] |
| other finalists | 36.0-39.0% | 32.0-38.0% |
| Sand / Pest Control on its pool | 66.7 / 58.7 | 66.7 / 58.7 |

The difference is within noise. Virizion (Top 4), Hydrapple, Rotom-Mow, Flapple and Vileplume reached the finalists in the off-meta run; the first run's
off-meta members (Roserade, Serperior) sat in weak slots. Better coverage did not lift mono-Grass: no team beats either baseline.
The off-meta island's finalists have not had the Battle Lab robust check.
