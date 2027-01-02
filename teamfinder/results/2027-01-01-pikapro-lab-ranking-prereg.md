# Team-ranking check against the Reg M-D Battle Lab: rules written BEFORE any game (2027-01-01)

Question: does the open-sheet lookahead, piloting both sides in the engine with both sheets visible, order the user's 10 teams and their matchups against the lab's 12 opponents like the real lab does?
The lab is a useful check, not the truth: its pilot is different, and 6 of the 12 opponents' sets are reconstructions (see below). The overall win-rate LEVEL is ignored.

Data: lab win rates of the 10 teams (user's numbers); per-matchup lab records (100 battles each) exist only for 3 teams (Dec 11, Clean Break, Island 2), from the three reports in `benchmarks/lab_md/`.
Opponents: `benchmarks/lab_md/battle_lab_md.json` (the lab-md-gap copy): 6 teams are real same-roster teams (`matched`), 6 are built per member (`guessed` items, abilities, natures, spreads). The searcher sees each side's sheet without stat points and natures.

Pilots (same matchups, same games layout): (1) the open-sheet lookahead on both sides, (2) the plain winner on both sides, (3) our bot (search-d1-allystay) on both sides through Showdown. Every team plays every one of the 12 opponents, half of the games on each side.
Team score = mean over the 12 opponents of the cell win rate (draws count 0.5). CIs: bootstrap over games within cells (10,000 resamples).

Measures (computed per pilot):
- A. Team order: Spearman correlation between the pilot's team scores and the lab's team rates. Applies only with at least 8 of the 10 teams runnable; with fewer it is reported, not judged.
- B. Matchups: Pearson correlation between the pilot's cell win rates and the lab's cell rates, over every cell with a lab record (3 teams x 12 opponents when all sheets exist; fewer now).
PASS for the lookahead: A >= 0.6 (point estimate) AND B(lookahead) > B(our bot) (point estimate; the 95% CI of the difference is reported and decides how strongly to read it).
Also reported: the same measures for the plain net, and for each pilot its 95% CIs.
Not runnable teams are listed with the reason; no set is guessed.

## Amendment (2027-01-02, written after the overnight games finished and BEFORE any ranking result was opened)
The user supplied per-matchup lab records (wins out of 100, draws noted) for all 10 teams x 12 opponents. Checked: each team's 12 wins sum to its lab rate exactly (496, 494, 492, 462, 418, 384, 366, 322, 314, 306 of 1,200), and the 3 teams already in the repo (Dec 11, Clean Break, Island 2) are identical cell by cell. Draws count as non-wins, as in the lab's rates.
Changes (everything else in the rule stands: A >= 0.6 and B(lookahead) > B(our bot), point estimates):
1. **B uses all 120 cells** (was 3 teams x 12). The original 3-team B (36 cells) is still printed.
2. **CIs that account for 10 teams and 12 opponents:** besides the game-level bootstrap, a cluster bootstrap resamples games within cells, teams and opponents with replacement (10,000 replicates); the cluster CI is the one to trust. The lab's own cell counts are treated as fixed.
3. B is also shown separately for the 6 opponents with guessed sets (2, 7, 8, 9, 11, 12) and the 6 with same-roster sets (1, 3, 4, 5, 6, 10): descriptive only.
