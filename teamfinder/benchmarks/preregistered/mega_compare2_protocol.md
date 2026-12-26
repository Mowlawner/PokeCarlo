# Pre-registration: Mega timing, second validation, written 2026-12-14 before any game

- **Option under test:** the existing `search-d1-megacmp` (`mega_compare=True`, margin 0.03, from `docs/mega-timing.md` and the first validation, which found
  -0.3 [-1.3, +0.6] on other teams and a different pool). Nothing is retuned. Each turn the designated Mega is available, the search values the best line with the Mega and the best plain line
  (the plain line sees the base form's typing, ability and stats) and waits only if the plain line beats the Mega line by more than 0.03; one Mega per battle.
  The only code change since is logging: each Mega-chance row now also carries the foe's active Pokemon, so delays can be reported by matchup.
- **Off arm:** `search-d1-allystay` (flat +0.45 bonus on the designated Mega, as in all earlier A/Bs).
- **Teams (frozen):** the no-prior doubles finalists `Search No Species Prior/Top 1..5` (Megas: Charizard x3, Froslass, Pyroar) and the mono-Grass team
  `Search Mono Grass/3 Top 4 (g5-9) (36.0%)` (Sceptile, Venusaur). The no-prior Top 1 and the mono-Grass team were also in the first validation; the opponent pool and dice here are new.
  "Takeout" still does not exist as a team in the repo.
- **Opponents:** 180 teams, `OpponentPool.sample(seed=20261216)` (unused; earlier pools 20261212-15, searches 9001), frozen in `mega_compare2_pool_20261216.txt` in this commit.
- **Seeds / pairing:** each team x arm is played with two independent CRN seeds (1 and 2), 2 games per opponent each (4 games per opponent per arm); the paired unit is (team, seed, opponent):
  on minus off, same dice. 6 teams x 2 arms x 2 seeds x 180 x 2 = 8,640 games. Greedy opponents, open sheets, `nice 19`, 2 workers.
- **Pass rule:** pooled paired difference (on minus off) over the 6 x 2 x 180 units, 95% normal CI, above 0; and no team's CI below 0 (same rule as before). Per-seed pooled values are also reported
  (the 2 seeds are the "paired by seed" check). Defaults unchanged unless it passes; even then the default change is for the user to decide.
- **Logged (descriptive):** per arm and team, battles where the designated Mega had a chance; evolved on the first chance, later, or never; turns waited; the foe Pokemon most often on the field when it waited
  (share of chance-turns with that foe active, at least 60 such turns); move-choice seconds per game.
