# No-prior-long island teams on the pkmn M-C and M-D pools, strong opponents (2026-12-14)

Protocol (committed before any game, amended once before results): `benchmarks/preregistered/noprior_long_protocol.md`. Script `scripts/experiments/noprior_long_rescore.py`. Data: `results/data/2026-12-14/noprior-long-rescore*`. Nice 19, 2 workers.
Source teams: `origin/noprior-long-mac` at `7d992f4`, frozen in `benchmarks/preregistered/noprior_long_teams.txt` (the user has since merged that branch into this one, so the bot has the Illusion and bare-name fixes; the 11 baselines' M-C numbers predate that merge).
Pilot `search-d1-allystay` vs the same policy, CRN 1, 720 games per team per pool, 25 runs, no failed jobs logged. Island names below are the Mac's finalists (each island's best, 1b = Island 2 with the Serperior slot-fill; the other fills lost on the Mac and are not scored).

## One ranked table (by M-C pool rate; 95% Wilson CI over games)

| # | Team | M-C pool | M-D pool | Flag |
|---|---|---|---|---|
| 1 | **1b** Island 2 Top 1 + Serperior (Milotic, Slowbro-Galar, Baxcalibur, Ceruledge, Annihilape, Serperior) | 71.7 [68.3, 74.8] | 71.0 [67.6, 74.2] | **real lab 44.3%** |
| 2 | Island 2 Top 1 (with Cryogonal) | 70.7 [67.3, 73.9] | 68.3 [64.8, 71.6] | **M-C illegal** (Cryogonal banned), played in M-D rules |
| 3 | Island 6 Top 4 (Mega Floette, Gyarados, Mimikyu, Ceruledge, Glalie, Watchog) | 70.0 [66.6, 73.2] | 66.7 [63.1, 70.0] | |
| 4 | Island 3 Top 4 (Mega Dragonite, Weavile, Tinkaton, Cinderace, Vaporeon, Pincurchin) | 68.8 [65.3, 72.0] | 61.9 [58.3, 65.4] | |
| 5 | Top 7 Glimmora | 65.4 [61.9, 68.8] | 65.1 [61.6, 68.5] | real lab 61.0% |
| 6 | Island 4 Top 1 (Mega Salamence, Snorlax, Sneasler, Volcarona, Tyranitar, Sylveon) | 64.4 [60.9, 67.9] | 62.8 [59.2, 66.2] | |
| 7 | Dec 11 no-prior Top 3 | 64.3 [60.7, 67.7] | 63.9 [60.3, 67.3] | |
| 8 | Dec 11 no-prior Top 1 | 62.2 [58.6, 65.7] | 65.0 [61.4, 68.4] | real lab 66.9% |
| 9 | No-prior Top 2 | 61.4 [57.8, 64.9] | 62.1 [58.5, 65.6] | |
| 10 | Island 1 Top 4 (Mega Pyroar, Heatran, Zoroark...) | 60.8 [57.2, 64.3] | 63.6 [60.0, 67.0] | **M-C illegal** (Heatran banned) |
| 11 | Anti25 | 59.6 [56.0, 63.1] | 57.2 [53.6, 60.8] | real lab 45.3% |
| 12 | Island 5 Top 4 (Mega Tyranitar, Mimikyu, Milotic, Tinkaton, Glimmora, Arcanine-Hisui) | 59.2 [55.5, 62.7] | 57.5 [53.9, 61.1] | |
| 13 | Sand | 57.1 [53.4, 60.7] | 59.3 [55.7, 62.8] | |
| 14 | Search/Top 1 | 56.0 [52.3, 59.6] | 51.4 [47.7, 55.0] | real lab 30.9% |
| 15 | No-prior Top 5 | 50.7 [47.0, 54.3] | 57.8 [54.1, 61.3] | **M-C illegal** (Terrakion banned) |
| 16 | No-prior Top 4 | 43.3 [39.8, 47.0] | 44.2 [40.6, 47.8] | |
| 17 | Pest Control | 42.2 [38.7, 45.9] | 41.0 [37.4, 44.6] | |
| 18 | Mono-Grass 3 Top 4 | 32.2 [28.9, 35.7] | 24.7 [21.7, 28.0] | **M-C illegal** (Decidueye's Choice Specs) |

M-C-illegal rows were played in M-D rules in both columns. Selection optimism: the island teams were the best of 30 finalists on a generated pool and the Dec 11 teams were chosen on earlier pools; neither was selected on the pkmn pools. The CIs are over games with the opponents held fixed, so a difference under about 3 points is a tie. The 1b M-C number reproduces the one in the lab-1b note (71.7).

## Calibration with five real lab results
M-C pool minus real: no-prior Top 1 62.2 vs 66.9, Search/Top 1 56.0 vs 30.9, Anti25 59.6 vs 45.3, Top 7 Glimmora 65.4 vs 61.0, 1b 71.7 vs 44.3. The bias is not a constant: -4.7, +25.1, +14.3, +4.4, +27.4. The two largest misses are Search/Top 1 and 1b; the pool's rank order of these five (1b highest) is the opposite of the real one at the top.
Mean bias +13.3, mean absolute error 15.2. Predicted real = M-C pool rate - 13.3, with a +-15 band, as a rough guide only.

## Which teams are most worth a real Battle Lab run (the rule fixed in advance)
Eligible (M-C legal, no real result, at least 59.2 = the Dec 11 Top 1's rate minus 3): Island 6 (70.0), Island 3 (68.8), Island 4 (64.4), Dec 11 Top 3 (64.3), No-prior Top 2 (61.4).
1. **Island 6 Top 4** (Mega Floette): the top eligible (tied with Island 3 within 3 points; its M-D rate is higher, 66.7 vs 61.9). Predicted real about 57 +-15.
2. **Island 3 Top 4** (Mega Dragonite): a different Mega and no shared species with the first. Predicted real about 55 +-15. Its M-D rate is 6.8 lower than its M-C rate, the largest drop among the picks.
3. **Dec 11 no-prior Top 3** (Mega Charizard Y): by the rule, Island 4 (64.4) and this team (64.3) tie, and the tie goes to the higher M-D rate (63.9 vs 62.8) and the smaller drop (0.4 vs 1.7). Predicted real about 51 +-15. It has the same core as the Dec 11 Top 1 whose real lab rate was 66.9%.

**A caution the rule did not include, and which I am not using to change the picks:** the 1b real run showed that the lab brings members our bot never brings (1b's two filler slots), and the pool overrates a team in that case. The Mac's note lists dead slots (bring rate under 10% in the search): Island 6 has Watchog (0.8%) and Island 3 has Pincurchin (2.1%), so both top picks carry one. Island 4 and Island 5 had no dead slot (lowest bring rates 26% and 32%). If a pick is swapped, Island 4 is the one team above threshold with no dead slot; that is a judgment call for you, not a result.
The Mac's fill attempts for those two slots lost on its own pool (Island 3: -5.0, Island 6: -4.7), so the original sheets were scored.

Defaults unchanged; no search run; nothing merged.
