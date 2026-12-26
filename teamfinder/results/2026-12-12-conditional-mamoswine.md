# Conditional Mamoswine bring (no-prior team, 12 Battle Lab opponents)

Team `Search No Species Prior/Top 1 (g7-17) (91.0%)`, pilot `search-d1-allystay`, opponents play `greedy`, 300 games per cell, common random numbers, nice 19, 2-way concurrency. Script `scripts/experiments/item3.py` (`cond-mamo`), table from `scripts/experiments/cond_report.py`, data `results/data/2026-12-12/cond-mamo.json`.

**Rule (fixed before running):** at preview, Mamoswine takes Empoleon's bring (and lead) slot only if some foe species can have Sand Stream / Sand Spit, or at least two foes are Rock-type (types and abilities from the dex, species only, no sets guessed). Otherwise the bring is the unchanged scorer choice.

**Which cells fire:** only Sand (Tyranitar sets Sand). Raichu Salamence and Snow have one Rock-type each (Arcanine-Hisui), Volcarona Glimmora one (Glimmora), so they do not fire. The other 11 cells therefore play exactly the baseline and their results are identical (same seeds), which the table confirms. The 12-opponent test is mostly a check that the rule does no harm elsewhere.

```
opponent                               base            cond-mamo          diff (95% CI)
Charizard Tailwind      76.0 [70.9,80.5]  76.0 [70.9,80.5]   +0.0 [ -6.8, +6.8]
Raichu Salamence        91.7 [88.0,94.3]  91.7 [88.0,94.3]   +0.0 [ -4.4, +4.4]
Archaludon Rain         97.3 [94.8,98.6]  97.3 [94.8,98.6]   +0.0 [ -2.6, +2.6]
Staraptor Raichu        86.3 [82.0,89.8]  86.3 [82.0,89.8]   +0.0 [ -5.5, +5.5]
Volcarona Glimmora      82.0 [77.3,85.9]  82.0 [77.3,85.9]   +0.0 [ -6.1, +6.1]
Sand                    14.0 [10.5,18.4]  21.0 [16.8,26.0]   +7.0 [ +0.9,+13.1]
Gengar Perish           73.3 [68.1,78.0]  73.3 [68.1,78.0]   +0.0 [ -7.1, +7.1]
Blastoise Salamence     58.0 [52.3,63.4]  58.0 [52.3,63.4]   +0.0 [ -7.9, +7.9]
Golisopod Raichu        94.7 [91.5,96.7]  94.7 [91.5,96.7]   +0.0 [ -3.6, +3.6]
Sun TR                  85.0 [80.5,88.6]  85.0 [80.5,88.6]   +0.0 [ -5.7, +5.7]
Tailroom                86.3 [82.0,89.8]  86.3 [82.0,89.8]   +0.0 [ -5.5, +5.5]
Snow                    71.3 [66.0,76.2]  71.3 [66.0,76.2]   +0.0 [ -7.2, +7.2]
12-opponent mean: base 76.3  cond-mamo 76.9  diff +0.58 [-1.12,+2.29]
```

Win rates in %, Wilson 95% CIs per arm, difference CI from the unpaired two-proportion normal approximation (conservative: the runs share seeds).

## Reading
- **Sand:** 14.0% -> 21.0%, +7.0 [+0.9, +13.1]. The interval just excludes 0, and it reproduces the earlier forced `mamo` result (13.2 -> 20.8). This is the only cell the rule changes.
- **Other 11 cells:** identical by construction, difference exactly 0 (the printed intervals are the width of an unpaired test and carry no information about these cells).
- **12-opponent mean:** 76.3 -> 76.9, +0.58 [-1.12, +2.29]. The gain is a 7-point change in one cell divided by 12; the mean's interval includes 0.
- So the conditional rule keeps the Sand gain without the Tailroom (-15) and Golisopod Raichu (-8) losses that the unconditional swap had. It is not a general improvement: it only helps the one matchup the rule was written around, and with only one triggering cell in the lab pool the rule is effectively "bring Mamoswine vs Sand". Whether it generalises to other Sand/Rock teams is untested; the M-D pool or the 180-opponent pool from the lead_fragility pre-registration would be the place to check.
- Selection note: the rule was designed after seeing that Mamoswine helped Sand (same 12 opponents), so the Sand number is optimistic as evidence for the rule. Defaults are unchanged.
