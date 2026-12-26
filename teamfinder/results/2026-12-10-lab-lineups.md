# The real lab replays fixed lineups: modelling them closes most of the calibration gap (2026-12-10)

Source: the user's two exported lab reports (`benchmarks/lab_reports/`, 100 battles per opponent, per-Pokemon brought / led /
credited KOs). Parser `teamfinder/labreport.py`, lineup table `benchmarks/lab_lineups.json`, policies `search-d1-labopp` /
`search-d1-lab`, measurement `benchmarks/labmeasure.py`. Copy runs: 400 games per opponent, CRN 1, 3 shards of 16 cells (about 25 min each).

## 1. The lab uses a few fixed lineups per matchup, and they depend on our team

- Every brought/led count in both reports is a multiple of 1/3 or 1/2 (33/67/100, 50/100): all **48 of 48** matchup-sides (24 opponent
  sides, 24 sides of our team) are explained exactly by **2 or 3 fixed lineups** (bring-4 plus lead pair) played in rotation.
  Opponent sides: 20 need three lineups, 4 need two. Our sides: 18 need three, 6 need two.
- Null check: 100 simulated matchups with random (and with skewed random) bring-4 picks were never explainable by 3 lineups or fewer (0 of 100 each).
- The lineups change with the team they face: Archaludon is brought 100/100 vs Anti25 and 67/100 vs Glimmora; Politoed leads 100 vs
  Anti25 and 33 vs Glimmora. So the lab does choose per matchup, but from a few fixed options, not game by game.
- The lab also pilots **our** team from fixed lineups (it chooses our bring and leads, not our bot).
- Counts fix the marginals but not how leads pair with benches, so 1 to 27 lineup sets are consistent per side; the replay draws one
  uniformly per game from the battle's seeded generator (deterministic under CRN). Marginals then match the lab to a mean of
  2.1 / 2.5 points of 100 for brought and 1.7 / 2.1 for led (Anti25 / Glimmora); the old opponents were off by 43 / 38 and 39 / 34.
- Caveat: the lineups are read off the two reports, so they exist only for these two teams. Other finalists cannot be re-scored this way.

## 2. Why `-rp` changed nothing

`search-d1-rp` was in use (the preview mode reaches GreedyPolicy). For Archaludon Rain vs Anti25 the robust bring score ranks the bring
with Archaludon first (0.829), but the final choice adds Mega optionality, support and synergy terms that move it to the
Charizard-Mega bring (Golisopod, Politoed, Charizard, Grimmsnarl). The lab never brings Charizard in that matchup. So the matchup score is not
what drops Archaludon; the Mega term outweighs it. I did not retune that term (the lab's own rule is unknowable from win rates), and the replay supersedes it.

## 3. Which opponents the copy underplayed (per-Pokemon KOs, 100 games per matchup, our default opponents)

Lab minus copy credited KOs per 100 games (our log-based credit is an approximation: the fainted mon's last attacker on the other side;
spread, weather and poison KOs are credited to the last mover):

| matchup | Pokemon | lab KO | copy KO | brought lab/copy |
| --- | --- | --- | --- | --- |
| Anti25 vs Blastoise Salamence | Blastoise | 141 | 0 | 100/100, led 100/42 |
| Anti25 vs Archaludon Rain | Archaludon | 123 | 0 | 100/0 |
| Anti25 vs Volcarona Glimmora | Basculegion-Male | 106 | 0 | 100/1 |
| Anti25 vs Sun TR | Indeedee-F | 113 | 7 | 100/200* |
| Anti25 vs Raichu Salamence | Arcanine-Hisui | 102 | 0 | 100/0 |
| Anti25 vs Staraptor Raichu | Milotic | 147 | 50 | 100/60 |
| Anti25 vs Raichu Salamence | Gholdengo | 96 | 7 | 100/8 |
| Anti25 vs Charizard Tailwind | Kingambit | 83 | 3 | 67/6 |

(*a duplicated roster entry double-counted by the recorder.) The underplayed Pokemon are the lab's main killers (Gholdengo,
Arcanine-Hisui, Milotic, Archaludon): our opponents did not bring them. Raichu has few KOs in the lab (6 to 52 per 100), which fits the
user's reading that the Electric hypothesis is weak apart from Archaludon. Totals: opponent KOs per 100 games lab 301 vs copy 207 (Anti25),
238 vs 210 (Glimmora); and our own team gets about 2 KOs per game in the lab but 3 to 4 in the copy.
With the lineups replayed the opponents' brought/led match, but credited KOs are still lower in the copy (250 vs 301 for Anti25, 207 vs 238 for Glimmora):
Politoed (98 vs 15), Staraptor (162 vs 91), Corviknight (109 vs 43), Basculegion (106 vs 38). That remaining gap is in-battle play, spreads or
KO crediting, not selection.

## 4. Calibration after matching the lab's lineups

Anti25 / Glimmora copy means vs real 45.3 / 61.0, our default opponents, then opponents replaying lab lineups (`search-d1` vs `search-d1-labopp`,
4800 games per team, 95% CI about +/-1.4), then both sides replaying them (`search-d1-lab` vs `search-d1-labopp`):

| condition | Anti25 copy | gap | Glimmora copy | gap | per-cell Pearson with real (A25 / Glim) | order |
| --- | --- | --- | --- | --- | --- | --- |
| default opponents (search-d1) | 73.1 | +27.8 | 70.1 | +9.1 | 0.42 / 0.52 | Anti25 first (real: Glimmora) |
| robust preview opponents (-rp) | 73.1 | +27.8 | 70.2 | +9.2 | 0.45 / 0.51 | Anti25 first |
| **opponents replay lab lineups** | 58.9 [57.5, 60.3] | **+13.6** | 71.6 [70.3, 72.8] | +10.6 | 0.74 / 0.58 | **Glimmora first** (matches real) |
| both sides replay lab lineups | 45.4 [44.0, 46.8] | **+0.1** | 64.2 [62.9, 65.6] | **+3.2** | 0.73 / 0.53 | Glimmora first |
| opp lineups, our side without Parting Shot at the partner | 58.8 | +13.5 | 72.1 | +11.1 | n/a | same |

Per opponent:

**Anti25 Top 2 Repaired** (copy win % / real; 400 vs 100 games, sd about 2.5 / 5)

| opponent | real | copy, old | copy, opp lineups | copy, both sides |
| --- | --- | --- | --- | --- |
| Charizard Tailwind | 53 | 63 | 64 | 41 |
| Raichu Salamence | 16 | 59 | 34 | 30 |
| Archaludon Rain | 17 | 96 | 57 | 25 |
| Staraptor Raichu | 12 | 62 | 33 | 38 |
| Volcarona Glimmora | 63 | 92 | 94 | 76 |
| Sand | 25 | 42 | 46 | 34 |
| Gengar Perish | 73 | 86 | 92 | 78 |
| Blastoise Salamence | 49 | 77 | 45 | 27 |
| Golisopod Raichu | 77 | 87 | 81 | 94 |
| Sun TR | 66 | 98 | 62 | 41 |
| Tailroom | 36 | 70 | 59 | 27 |
| Snow | 57 | 47 | 42 | 35 |
| **mean** | **45.3** | 73.2 | 59.1 | 45.5 |

**Top 7 Glimmora** (copy win % / real; 400 vs 100 games, sd about 2.5 / 5)

| opponent | real | copy, old | copy, opp lineups | copy, both sides |
| --- | --- | --- | --- | --- |
| Charizard Tailwind | 56 | 70 | 76 | 55 |
| Raichu Salamence | 49 | 61 | 53 | 37 |
| Archaludon Rain | 63 | 89 | 87 | 75 |
| Staraptor Raichu | 41 | 30 | 55 | 38 |
| Volcarona Glimmora | 85 | 68 | 95 | 85 |
| Sand | 70 | 90 | 80 | 68 |
| Gengar Perish | 75 | 60 | 61 | 51 |
| Blastoise Salamence | 57 | 80 | 94 | 86 |
| Golisopod Raichu | 84 | 96 | 91 | 80 |
| Sun TR | 82 | 70 | 59 | 78 |
| Tailroom | 36 | 57 | 62 | 83 |
| Snow | 34 | 68 | 46 | 34 |
| **mean** | **61.0** | 69.9 | 71.6 | 64.2 |

Reading it:
- Matching the opponents' lineups alone halves Anti25's gap and flips the order to the real one (Glimmora first). Archaludon Rain falls 96 to 57
  and Sun TR 98 to 62, Blastoise Salamence 77 to 45, Raichu Salamence 59 to 34. Glimmora's gap does not shrink (+9.1 to +10.6): it was already close and the replay
  makes Blastoise Salamence worse for it (94 vs real 57).
- Also matching **our own** lineups gets both means close to real (Anti25 +0.1, Glimmora +3.2). Caution: those lineups were read off the same reports we compare against, so the mean agreement
  is fitted, not validated. The cell-level agreement (Pearson 0.73 / 0.53, from 0.42 / 0.52) is the more informative number and is also in-sample for these two teams.
- Consequence for the user: for Anti25 our bot's own bring/lead choices are worth about **+13.5 points** over the lab's lineups (58.9 vs 45.4 vs the same opponents, same code),
  for Glimmora about +7. The real-lab numbers are the team under the lab's piloting of it, so the lab understates a team whose lineups our bot picks better, and that gap differs by team
  (this is the lead-regret question).
- Suspect cells with opponent lineups replayed: Archaludon Rain (still +40 for Anti25: copy 57 vs real 17), Snow, Gengar Perish, Sun TR, Blastoise Salamence, Tailroom, Volcarona Glimmora.
  Archaludon Rain is the largest unexplained cell: with both sides replayed it is 25 vs 17, so the remainder there is our own lineup, not Archaludon's play.
- No finalist re-ranking can be done beyond these two: the lab's lineups for the other finalists are unknown.

## 5. Bot-play note: Parting Shot at the partner (spectated game)

The user's observation holds. The bot enumerates every legal target of a single-target status move, partner included, and the status value is flat (0.25 for Parting Shot) regardless of the target. The search simulation
treats an ally-targeted Parting Shot as hitting the first foe. So the partner's Atk and SpA drop (-1 on Dragonite) while the model thinks a foe's did.
Across the logs from this session Parting Shot was aimed at the partner 22 of 57 times; Hypnosis 6 of 13; Strength Sap 3 of 13; no other status move shows it.
Does search-d1 value its own side's stat drops? Through the damage calcs yes (boosts are carried in the calc), but not as a cost of the move: the drop on the partner is never modelled.

Fix: `ally_status=False` (`search-d1-noally`, tag `sdn`) removes partner targets for harmful single-target status moves (whitelist `ALLY_STATUS_OK`: Heal Pulse, Helping Hand, Instruct, ...).
Default stays `True` so every earlier number is comparable. Check on 4 Glimmora matchups, 15 games each: Parting Shot at the partner 10 of 22 uses with `search-d1`, 0 of 22 with `search-d1-noally`.
Win-rate effect on the Battle Lab copy (4800 games per team): Anti25 58.8 vs 58.9, Glimmora 72.1 vs 71.6, no measurable change. The remaining part of the spectated sequence (Incineroar switching straight back in) is a separate pivot-value question I did not change.

## Not done / limits

- The lab's lineups are known for two teams only; the replay is a calibration instrument, not a predictor for new teams.
- KO crediting is approximate, and the lab's rule is unpublished.
- The in-battle play gap (credited KOs) is not closed.
