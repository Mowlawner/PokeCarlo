# Real Battle Lab vs our copy: the no-prior team (Search No Species Prior/Top 1 (g7-17)) (2026-12-11)

Team: Tyranitar, Mimikyu, Zoroark-Hisui, Mamoswine, Empoleon, Mega Charizard Y. Real lab (user, 30 games per opponent, 360 games): **241-119, 66.9% [61.9, 71.6]**.
Our copy (post-Disguise-fix, pilot `search-d1-allystay`, 400 games per cell, CRN, open sheets; `results/data/2026-12-11/disguise-merged.json`): mean 76.5 vs greedy,
64.8 vs `search-d1`, **70.6 averaged** (the "~71"). The mean is inside the real interval. Light checks only (72 games, 2 workers, low priority).

## Per matchup (real cells are 30 games: sd about 8 points, Wilson 95% in brackets)

| opponent | real | copy vs greedy | copy vs search-d1 | read |
|---|---|---|---|---|
| Sand | 5-25, 16.7 [7, 34] | 13.2 | 15.2 | **matches**; the copy already knew this is the team's worst cell |
| Blastoise Salamence | 13-17, 43.3 [27, 61] | 59.8 | 27.3 | between the two bots (the two bots disagree by 32 points here) |
| Volcarona Glimmora | 30-0, 100 [89, 100] | 78.5 | 57.0 | **copy underrates by 21-43 points** (largest miss) |
| Sun TR | 26-4, 86.7 [70, 95] | 85.8 | 81.0 | matches |
| Golisopod Raichu | 25-5, 83.3 [66, 93] | 95.2 | 88.5 | copy 5-12 high, inside the interval for search-d1 |
| other 7 (counts for the other cells were not given) | 142-68, 67.6 combined | | | |

Charizard Tailwind, Raichu Salamence, Archaludon Rain, Staraptor Raichu, Gengar Perish, Tailroom, Snow: real per-cell numbers not supplied; the copy gives 67-76, 85-91, 97-98, 65-88,
75, 59-88, 61-71. Their pooled real rate (67.6%) is below the copy's pooled value for those seven (about 76 averaged), so the gap is spread over the cells I cannot see, not concentrated in the five.

Takeaways: (1) the weak cell (Sand) is predicted correctly, so the copy's ranking of this team's problems is useful; (2) the opposite miss, Volcarona Glimmora 30-0 vs 57-79, is the only
cell outside the intervals; (3) the real lab's Mega Tyranitar Sand result is consistent with the copy's 13-15, so the bring gap below is not what makes that cell bad.

## The bring gap (existing code + a 72-game check, 6 games per Battle Lab opponent, pilot vs greedy)

Our bring is almost fixed: **Tyranitar + Mimikyu + Charizard in 12/12 matchups, Empoleon in 11/12**. Mamoswine is brought 4/72 (5.6%, all in Snow, 4 of 6), Zoroark-Hisui 7/72
(Archaludon Rain 5/6, Snow 2/6). (Earlier logs: Zoroark-H 32-39% across random opponents, Mamoswine 4-6%; the Battle Lab opponents bring Zoroark-H less.)

Score breakdown of the best brings (`GreedyPolicy` trace, `scripts/overnight/bring_trace.py`), Sand opponent:

| bring | total | cover | avg | mega | support | synergy | extra |
|---|---|---|---|---|---|---|---|
| Ty Mimikyu Empoleon Charizard | **1.847** | 0.790 | 0.199 | 0.247 | 0.210 | 0.300 | **0.101** |
| Ty Mimikyu Zoroark-H Charizard | 1.762 | 0.776 | 0.148 | 0.247 | 0.290 | 0.300 | 0.000 |
| Ty Mimikyu Mamoswine Charizard | 1.741 | 0.776 | 0.194 | 0.247 | 0.210 | 0.300 | 0.014 |

Mechanics behind it:
1. **Synergy 0.30 is for sand/sun partners only** (Tyranitar and Charizard both abuse the other weather, the formula credits a setter with each abuser). Subsets without Tyranitar lose 0.15 and
   Charizard is kept by the Mega term, so the first three slots are fixed and the fourth slot is a 0.05-0.10 contest.
2. **Empoleon wins that slot through `extra` (0.10), not through matchup**: Competitive (`lead.py` `punish` 0.35) times the chance the foe lead has an Intimidate user (about 0.48 in Sand, Salamence).
   Snow has no Intimidate, `extra` is 0 for all three, and Mamoswine is chosen (cover 0.667 vs 0.618). So the "Intimidate-punish" bring bonus is the whole reason Mamoswine stays home in the other 11 cells.
3. **`cover` is a max over the bring** (best answer per foe), so a Pokemon that is the second-best answer to many foes adds nothing. Mamoswine's `cover` equals Zoroark-H's (0.776) in Sand and in
   Blastoise Salamence (0.641), and `avg` (0.194 vs 0.148) is halved and weighted 0.5. Priority (Ice Shard into Salamence/Excadrill-type foes), the Rock Slide-resistant bulk and Ground coverage
   are not valued as such.
4. Zoroark-H: `support` 0.29 (Icy Wind) is its edge, yet it loses to Empoleon's 0.10 `extra` in Sand and Blastoise Salamence by 0.085 and 0.013. It is close to a coin flip in most cells, matching the lab leaving it home.

What I cannot say: **what the real lab brings with the other three slots.** Its per-team reports (`benchmarks/lab_reports/`) hold only Anti25 and Glimmora; no report for this team is in the repo.
If you drop the export into `benchmarks/lab_reports/` I can derive its fixed lineups (`labcompare.py build`) and compare cell by cell. Whether bringing Mamoswine instead of Empoleon wins more games is
**untested** (the 6-game cells carry no signal); the test is a forced-bring run (`benchmarks/force_preview.py`), which belongs with item 3 (Sand) once heavy work is allowed.
Candidate small change: lower the Competitive bring bonus (`W_BRING_PUNISH`) or make it need a Competitive attacker that survives the Intimidate turn; measure on Sand and the whole lab before keeping it.
