# Open-team-sheet lookahead pilot: rules written BEFORE any game (2027-01-01)

What is built: a lookahead that is allowed to know only what a player knows at an official event: its own team in full, the opponent's open sheet (species, item, ability,
moves; NOT stat points, IVs or nature, and NOT which four are brought), the public battle log and its own past choices. Hidden state is sampled by a particle filter that
replays the battle in the engine (`dbl_ots_search_b.py`). The searcher is the stage (b) winner, as in the leaky upper bound, scoring each candidate by the winner's value head one turn ahead.

Comparison: OTS lookahead vs the plain winner (no search), same jobs (same battle seeds), unseen "hourly" pairs, both team orders, opponent = engine simple_heuristics.
Our bot cannot be used: it runs on a Showdown server, and a server game gives the searcher no engine battle to fork and no opponent choice texts (they would have to be rebuilt from the log; not built).

Rules (all must hold for PASS):
1. VALIDITY (no games needed): on at least 30 constructed position pairs that have the identical public log but different opponent hidden information (other stat points/natures for every
   opponent Pokemon, and different unrevealed Pokemon in the back slots), the search picks the same joint action and returns the same scores in 100% of pairs.
2. The belief is alive (at least one particle matches the public log) at >= 70% of the decisions where the search is tried; dead-belief decisions fall back to the plain net and are counted.
3. GAIN: paired (by team pair) win rate of the OTS lookahead minus the plain net vs simple_heuristics >= +5.0 points with the lower 95% pair-resampled CI end above 0.
4. It is not slower than 3 s per searched decision on 1 core + GPU (otherwise it is not a usable teacher).
Reported either way: switches per game, repeated Protect, games per hour, games needed to compare 4 teams, how much of the gain could come from the sheet.
The leaky upper bound with the same net and K4+R4 was +19 to +20 points (true hidden state in the forks); a fair search is expected to be well below that.
