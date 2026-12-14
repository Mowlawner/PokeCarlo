# Strong opponents as the default, re-score, and the Search/Top 1 diagnostic (2026-12-14)

Protocol (committed before any game): `benchmarks/preregistered/strong_opponent_protocol.md`. Scripts: `pkmn_rescore.py`, `mega_validation2.py` (`--opponent-policy`, default `search-d1-allystay` = ours; `greedy` is explicit and reproduces the old files), `diag_search_top1.py`. Data: `results/data/2026-12-13/strong-rescore*`, `diag-search-top1*`. Nice 19, 2 workers. No library or CLI default changed (the library already used our policy for opponents). `bias_validation.py` already used the same policy on both sides.

**Not included:** "each noprior-long island's best". Those teams are not on this machine or on origin (the Mac run is not merged), so nothing was substituted. Add them once merged.

## Re-score: pilot `search-d1-allystay` vs `search-d1-allystay`, CRN 1, 720 games per cell

Win rate % (95% Wilson CI over games, pkmn pool only; the lab copy is 12 teams x 60 games, so its CI is about +-3.5).

| Team | pkmn M-C strong | pkmn M-C greedy | lab copy strong | lab copy greedy | real lab |
|---|---|---|---|---|---|
| No-prior Top 1 (Dec 11) | 62.2 [58.6, 65.7] | 77.1 | 63.3 | 76.1 | 66.9 |
| No-prior Top 2 | 61.4 [57.8, 64.9] | 76.0 | 58.6 | 72.5 | |
| No-prior Top 3 (Dec 11) | 64.3 [60.7, 67.7] | 76.9 | 62.2 | 77.6 | |
| No-prior Top 4 | 43.3 [39.8, 47.0] | 60.0 | 41.5 | 53.5 | |
| Sand | 57.1 [53.4, 60.7] | 70.6 | 58.9 | 71.5 | |
| Pest Control | 42.2 [38.7, 45.9] | 56.4 | 47.2 | 65.4 | |
| Search/Top 1 | 56.0 [52.3, 59.6] | 63.9 | 48.9 | 61.4 | 30.9 |
| Anti25 | 59.6 [56.0, 63.1] | 73.1 | 69.3 | 80.3 | 45.3 |
| Top 7 Glimmora | 65.4 [61.9, 68.8] | 81.2 | 67.6 | 83.1 | 61.0 |
| No-prior Top 5 (M-C illegal, played in M-D rules) | 50.7 [47.0, 54.3] | 66.5 | 48.1 | 61.0 | |
| Mono-Grass 3 Top 4 (M-C illegal, played in M-D rules) | 32.2 [28.9, 35.7] | 41.7 | 12.9 | 27.1 | |

Teams are selected on a different pool or not at all for these numbers; the no-prior teams were selected on earlier pools (selection optimism applies to them as before).

- **Ranking:** nearly unchanged. Spearman strong vs greedy 0.98 on the pkmn pool (11 teams) and 0.95 on the lab copy. Strong opponents lower every team's rate (by 8 to 17 points on the pkmn pool; Search/Top 1 least, 7.9) but barely reorder them. Only Top 1 and Top 3 swap places (62.2 vs 64.3) and Top 5 / Search/Top 1 swap, all inside the CIs.
- **Predicted vs real lab, four teams (n = 4, no significance claim):**

| Source | Mean abs error | Bias | Spearman |
|---|---|---|---|
| pkmn M-C pool, strong | 12.1 | +9.8 | +0.80 |
| our lab copy, strong | 13.1 | +11.3 | +0.20 |
| pkmn M-C pool, greedy (old) | 22.8 | +22.8 | +0.80 |
| our lab copy, greedy (old) | 24.2 | +24.2 | +0.40 |

  Strong opponents halve the error, as the lab-gap study found. A bias of about +10 remains in both sources. The pkmn pool ranks the four teams as the real lab does for three of four positions (rho 0.80); the lab copy does not (0.20; it puts Anti25 above Top 1 and Glimmora).
- **Misses that remain:** Search/Top 1 is predicted 56.0 / 48.9 vs 30.9 real, Anti25 59.6 / 69.3 vs 45.3. No-prior Top 1 (62.2 / 63.3 vs 66.9) and Glimmora (65.4 / 67.6 vs 61.0) are close.
- Both pools still lower-bound nothing: do not read the strong numbers as the real lab rates.

## Diagnostic: Search/Top 1 vs Gengar Perish and Blastoise Salamence (our lab copy, 60 games each, CRN-free seed 5, descriptive)

Real lab: 16% vs Gengar Perish, 4% vs Blastoise Salamence. Pilot `search-d1-allystay`; opponent strong or greedy. "Brought" = species seen on the field (a mon never sent out is not seen).

| Matchup | opp pilot | our win | real |
|---|---|---|---|
| Gengar Perish | strong | 57/60 = 95.0% | 16% |
| Gengar Perish | greedy | 57/60 = 95.0% | 16% |
| Blastoise Salamence | strong | 29/60 = 48.3% | 4% |
| Blastoise Salamence | greedy | 38/60 = 63.3% | 4% |

**Our bring/lead (identical shape in both matchups):** Farigiraf and Staraptor in every game, Maushold nearly every game, Pyroar in 37 to 47 of 60. Leads: Farigiraf + Staraptor 49/60 vs Gengar; Maushold + Staraptor 43/60 vs Blastoise Salamence. Staraptor Mega Evolves on turn 1 in 53 (Gengar) and 59 (Blastoise Salamence) of 60 games.

**Opponent's lineup in our copy vs what the lab uses (the lab's opponent lineups are only known from the Anti25 and Glimmora reports, which faced different teams; there is no lineup table for Search/Top 1, so the lab-forced lineup against it is unknown and cannot be replayed):**
- *Gengar Perish:* our copy's opponent leads Gengar + Incineroar (53/60) and brings Gengar, Incineroar, Politoed, Vivillon every game; **Archaludon and Rillaboom are never brought.** In the lab's lineups against Anti25 and Glimmora, Archaludon is brought and led in every lineup, Politoed in every lineup, and Gengar in only 3 of 9 (Anti25) and 2 of 6 (Glimmora).
- *Blastoise Salamence:* our copy's opponent never brings Sneasler (Basculegion in 33/60, Kingambit in 27/60, Indeedee 57/60). The lab's lineups bring Sneasler in 1 of 3 (Anti25) and 10 of 15 (Glimmora) and lead with it in 1 and 10.
- So at least in the lineups known for other teams, the lab's opponent plays a different bring/lead from ours (Archaludon-led rain; Sneasler brought). Whether the lab uses those lineups against Search/Top 1 is not known.

**First three turns (our copy):**
- *Gengar Perish:* the commonest line is turn 1 Staraptor Close Combat + Farigiraf Psychic into Gengar Perish Song / Incineroar Darkest Lariat (strong opponent) or Sludge Bomb (greedy opponent). Gengar is led in 53/60 and is targeted immediately; in the three logged games Perish Song is cast once, in turn 1, and the games end well before the Perish count runs out. The strong opponent Mega Evolves Gengar in 26/60 games (greedy 6/60).
- *Blastoise Salamence:* the strong opponent leads Blastoise + Indeedee (29/60) or Blastoise + Kingambit; Indeedee Follow Me redirects Staraptor and Maushold, and Blastoise Water Spout is used from turn 1. In the losses (first logged games) our Staraptor Close Combat hits Salamence/Blastoise and Salamence Hyper Voice plus Water Spout win the exchange; Salamence Tailwind appears by turn 3. The strong opponent Mega Evolves Blastoise in 44/60 and Salamence in 15/60 games. Our copy shows a gap between the two opponent pilots here (48.3% vs 63.3%) that is absent vs Gengar (95% both).

**What this does and does not show.** In our copy Search/Top 1 beats Gengar Perish 95% even against a strong pilot. The first logged turns show no sign of our Perish Song problems from the opponent side: its Gengar is attacked down quickly. Why the real lab result is 16% is not explained by anything measured here. What is measured: our copy's opponents choose bring/leads that differ from the lab's known lineups for other teams (Archaludon rain lead and Sneasler brought, never brought in our copy), our own bring/leads are one fixed pattern, and our copy's win rate is far above real for both matchups. A test that swaps in the lab's opponent lineups needs lineups for Search/Top 1, which the lab reports we hold do not provide. Defaults unchanged; no hypothesis was pre-registered, so nothing here is a result.
