# Pre-registration: strong-opponent re-score and Search/Top 1 diagnostic, written 2026-12-14 before any game

## Default change (scripts only)
`pkmn_rescore.py` and `mega_validation2.py` now take `--opponent-policy`, default `search-d1-allystay` (the pilot's own policy); `--opponent-policy greedy` reproduces the old runs (their files are unchanged).
`bias_validation.py` already used the same policy on both sides (`greedy-mt`); `lab_gap.py` names its opponent policy per arm. The library/CLI default (`opponent_policy = policy`) is unchanged.

## Re-score (strong opponents, `search-d1-allystay` vs `search-d1-allystay`, CRN 1)
- Pools: the frozen pkmn doubles M-C held-out pool (180 teams, 4 games each, 720 games per team) and our 12-team lab copy (60 games per opponent, 720 per team). Same format rules as the greedy re-score (M-C-illegal teams in `doubles-md`).
- Teams: the same 11 as the greedy re-score: no-prior Top 1-5 (Dec 11 Top 1/Top 3 and the mega-compare finalists), Sand, Pest Control, mono-Grass `3 Top 4`, plus the lab-reference teams `Search/Top 1`, `Lead/Anti25 Top 2 Repaired`, `Lead/Top 7 Glimmora`.
- **"Each noprior-long island's best" cannot be included**: no such teams exist on this machine or on origin (the Mac run has not been merged). Not substituted.
- The generated pool and the singles Takeout are not re-run.
- Reported: win rate with Wilson 95% CI per team and pool; the strong ranking next to the greedy ranking (Spearman between them); predicted (pkmn pool, lab copy) vs real lab for the four teams with real numbers (MAE, bias, Spearman; n = 4, no significance claim).
- Nothing is selected on these numbers; the greedy-opponent numbers are the existing `data/runs/pkmn_rescore.json`.

## Diagnostic: Search/Top 1 vs Gengar Perish and Blastoise Salamence
- Our copy, `Search/Top 1` piloted by `search-d1-allystay` against the lab's opponent piloted by `search-d1-allystay`, and the same with our side forced to the lab's bring/leads (`search-d1-allystay-labours` is not usable here: `lab_lineups.json` has no Search/Top 1 entry).
- Bring/lead: the distribution of our brought four and leads over 60 games per matchup (from battle logs), compared with the lab-forced lineup if the benchmark data has one for those matchups; if it does not, say so and compare to the real-lab 4% / 16% result only qualitatively.
- First three turns: logged moves of both sides' actives over 20 logged games per matchup; quote the most common line and the turn-1..3 outcomes.
- Descriptive only; no hypothesis is tested and no default changes.
