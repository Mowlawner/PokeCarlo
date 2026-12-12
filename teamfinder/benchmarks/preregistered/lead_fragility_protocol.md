# Pre-registration: lead_fragility validation (written 2026-12-12, before any game was played)

Question: does `lead_fragility` (the `frag100` setting, weight 10.0) improve the search pilot's win rate on opponents that played no part in tuning it?

- **Opponents:** the 180 teams in `lead_fragility_pool_20261212.txt`, sampled with `OpponentPool.sample(seed=20261212)` from the usage prior (no constraints). The seed was never used before (tuning used the 12 Battle Lab teams; earlier checks used the M-D pool, Sand, Pest Control and the Top 1-3 `search-d1` opponents; held-out searches use seed 9001). The list is frozen in this commit; the script refuses to resample.
- **Teams:** `Search No Species Prior/Top 1 (g7-17) (91.0%)`, `Fixtures/Sand`, `Fixtures/Pest Control` (as in `my_teams.txt`).
- **Arms:** `search-d1-allystay` (off) vs the same pilot with `lead_fragility=10.0` (`item3.register("frag100")`). Opponent policy `greedy`. 4 games per opponent per arm, common random numbers, so arms are paired by opponent and game seed.
- **Primary outcome:** mean paired per-opponent win-rate difference (frag100 minus off), pooled over the 3 teams, with a 95% normal CI over the 180 x 3 opponent-level differences. Also reported per team, plus each arm's win rate with a 95% Wilson CI.
- **Decision rule:** `frag100` counts as validated only if the pooled paired-difference CI excludes 0 on the positive side, and no team's CI excludes 0 on the negative side. Anything else means "not validated". Defaults are not changed either way.
- **Not done:** no tuning, re-weighting or re-running after seeing results; one run, as specified.
- **Caveat:** greedy opponents on usage-sampled teams; Battle Lab AI behaviour differs.
