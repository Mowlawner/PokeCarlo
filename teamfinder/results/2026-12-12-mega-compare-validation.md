# Mega timing by search (`mega_compare`): not validated

Option `search-d1-megacmp` (= `search-d1-allystay` + `mega_compare=True`, margin 0.03): no flat Mega bonus; the one-turn search prices the best line with the
designated Mega against the best plain line (base typing, ability, stats) and waits only if the plain line wins by more than 0.03. Doubles only. Off by default.
Protocol, teams and pool were committed before play (`benchmarks/preregistered/mega_compare_protocol.md`, commit afe4b68; pool seed 20261214, 180 opponents).
7,200 games (5 teams x 2 arms x 180 opponents x 4 games), greedy opponents, CRN, nice 19, 2 workers. Takeout: no team of that name exists in the repo, so not run.

| Team | off (flat bonus) | on (compare) | paired diff on - off (95% CI) |
|---|---|---|---|
| No-prior Top 1 (Charizard Y) | 81.8% [78.8, 84.5] | 81.9% [79.0, 84.6] | +0.1 [-2.0, +2.3] |
| Usage Prior Top 3 (Inner Focus Dragonite) | 79.3% [76.2, 82.1] | 79.4% [76.3, 82.2] | +0.1 [-2.0, +2.3] |
| MD Anti25 Top 9 (Sceptile, Dragonite, Pyroar) | 71.2% [67.8, 74.4] | 69.0% [65.6, 72.3] | -2.2 [-4.5, +0.0] |
| Mono Grass 3 Top 4 (Sceptile, Venusaur) | 42.4% [38.8, 46.0] | 41.7% [38.1, 45.3] | -0.7 [-3.1, +1.7] |
| Normal 3 triple Mega (Staraptor, Pyroar, Audino) | 70.0% [66.6, 73.2] | 71.0% [67.6, 74.2] | +1.0 [-0.7, +2.7] |
| **All five (n = 900 opponent-team pairs)** | 68.9% [67.4, 70.4] | 68.6% [67.1, 70.1] | **-0.3 [-1.3, +0.6]** |

Rule (pooled CI above 0 and no team's CI below 0): **not validated**. The pooled interval is centred near 0; the one team close to excluding 0 is on the negative side.

## How often it delays (our pilot only, designated Mega's chances)
- The baseline already delays: in `off`, the designated Mega evolved on its first chance in 3,248 of 3,530 battles with a chance (92.0%), later in 230, never in 52 (a delay of 323 turns of 3,801 with a chance, 8.5%). The flat +0.45 bonus is not a hard turn-1 rule: another line (Protect, a switch, a KO) can outscore it.
- `on`: first chance 3,230 of 3,529 (91.5%), later 214, never 85; 352 of 3,796 turns waited (9.3%). The compare itself said "wait" on 339 turns.
- So the totals barely move; the *which* turns change. Waited turns by Pokemon, off -> on: Pyroar 55 -> 102, Venusaur 6 -> 36, Sceptile 2 -> 12, Staraptor 32 -> 54, Dragonite 37 -> 59, Charizard 191 -> 89 (Charizard Y waits less: the sun-turn gain is seen).
- Never-evolved battles rose 52 -> 85: the compare sometimes waits until the holder is gone. The waits are chosen on one-turn reward only, which gives no value to the Mega's lasting stats, so a delay that is slightly better this turn can lose the Mega.
- Example waits (turn, Mega line value vs plain line value): Charizard turn 1 -0.37 vs -0.12, turn 4 -0.43 vs +1.16, turn 5 +1.20 vs +1.24 (a 0.04 margin, right at the 0.03 threshold).

## Cost
Move-choice time per game was 0.05 s in both arms (8.9 vs 9.0 decisions per game), and wall time per team (720 games) was 62-85 s for both. No measurable cost.

## Reading
The comparison does what the unit tests show (Dragonite vs a Fake Out lead and Sceptile vs Ice Beam wait; Charizard Y evolves), but those cases are rare in the benchmark pool, and the extra waits it makes elsewhere (Pyroar, Venusaur, Staraptor) are close calls decided by a one-turn reward that ignores the Mega's lasting value. Net effect is zero within noise with a hint of loss on the Sceptile/Dragonite/Pyroar team. A version that adds a lasting-value term to the Mega branch is the obvious next variant; it has not been tried and the margin was not tuned. No defaults changed.

Data: `data/2026-12-12/mega-compare-validation.json.gz` (per opponent counts, per-turn Mega events). Script: `scripts/experiments/mega_validation.py`.
