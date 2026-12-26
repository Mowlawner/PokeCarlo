# Protocol: why our sim is far off the real Reg M-D Battle Lab (pre-registered 2026-12-26, before any games)

Diagnostic only. No search, no default changes. Script: `scripts/labmd/lab_md_check.py` (scores) and
`scripts/labmd/cell_measure.py` (move use / KOs).

## Real data

Three user reports in `data/lab-md/` (1,200 games each, 100 per opponent, 12 new M-D opponents). Draws count as
non-wins:
- Dec 11 team: 496/1200 = 41.3%.
- Clean Break: 418/1200 = 34.8%.
- Island 2 Cryogonal: 314/1200 = 26.2%.

## Lab copy (evaluation only, never search)

`scripts/labmd/build_copy.py` writes `benchmarks/battle_lab_md.json` from the report rosters and moves, using
pkmn/teams pastes (`vendor/pkmn-teams-new`, commit recorded in the file).
- **Same-roster real team** where one exists: the candidate whose moves best match the reported moves.
- **Otherwise per member:** the pkmn set of that species with the best move match. Items are kept distinct (Item Clause).
- **Labels:** every item, ability, nature and spread is labelled `matched` (a real team with the same six) or `guessed`.
  Every move is labelled `seen`, `unseen` or `filled from report`.
- **Missing reported moves** are placed on a member whose bring count allows them, preferring species that carry the move
  in real sets.

No file under `benchmarks/battle_lab_md.json` is read by search code.

## Arms (our team = player A; pilot `greedy-mt`, the search pilot, on both sides; CRN 20261226; 2 workers, nice 19)

| arm | our policy | opponent policy |
| --- | --- | --- |
| own | greedy-mt | greedy-mt |
| labbring | greedy-mt+lab100 | greedy-mt |
| forced | greedy-mt-labmd-ours (our bring and leads cycled through the lab's lineups, `benchmarks/lab_lineups_md.json`) | greedy-mt |
| forcedboth | greedy-mt-labmd-ours | greedy-mt-labmd-opp (the opponents' lab lineups too) |

**Blend** = (own + labbring) / 2, which is how searches score.

**Pools:**
- **Lab copy:** 12 opponents × 200 games per arm and team.
- **Held-out pool:** the search's pool, seed 9001, 150 opponents × 4 games, own and labbring only.

## 2. Reproduce (main test)

**Pass** if both hold:
- **Order:** the blend ranks the three teams in the real order, Dec 11 > Clean Break > Cryogonal.
- **Gaps:** each of the three pairwise gaps is within ±10 points of the real gap. The real gaps are 6.5 (Dec 11 −
  Clean Break), 8.6 (Clean Break − Cryogonal) and 15.1 (Dec 11 − Cryogonal).

Matching the average does not count.

**Also reported over the 36 team × opponent cells (blend vs real):** MAE, mean bias (sim − real), and Pearson and
Spearman correlation.

## 3. Split the miss (Cryogonal and Dec 11)

For each team:

    miss = held-out blend − real lab
         = [held-out blend − lab-copy blend]         tougher opponents
         + [lab-copy blend − lab-copy forced]        bring choice, ours (lab bring frequencies forced)
         + [lab-copy forced − lab-copy forcedboth]   bring choice, the opponents'
         + [lab-copy forcedboth − real]              what's left: piloting, mechanics, guessed sets

**CIs (95%):**
- **Lab-copy terms:** paired over the 12 opponents (same CRN seeds), t interval on per-opponent differences.
- **Held-out vs lab copy:** the two pools are independent; normal interval with each pool's standard error clustered by
  opponent.
- **What's left:** the forcedboth standard error (by opponent) combined with the real result's binomial standard error.

## 4. Biggest gaps

The three worst cells by |blend − real| among the 36, plus:
- Cryogonal vs Dondozo Psychic Terrain (real 2-98);
- Cryogonal vs the three Primarina teams (Camerupt Trick Room, Froslass Aurora Veil, Dondozo Psychic Terrain).

200 games per cell (half own, half labbring). Compare per Pokémon: bring rate, move uses per 100 battles, and credited KOs
with the report. KOs in our sim are credited to the last opposing Pokémon whose move damaged the fainted one, which
approximates the lab's rule.

## 5. Recommendation

One fix, with the lab result that would show it worked. Nothing is changed in this branch.
