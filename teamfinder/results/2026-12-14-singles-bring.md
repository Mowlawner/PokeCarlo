# Lab-like bring in singles (bring 3 of 6): the 10 singles finalists, own vs random bring

Protocol: `benchmarks/preregistered/singles_bring_protocol.md` (commit d29504f, before any study game).
Script: `scripts/experiments/singles_bring.py`.
Data: `results/data/2026-12-14/singles-bring*.json(.gz)` and `singles-bring-analyse.txt`. To re-run the analysis,
gunzip the results to `data/runs/singles_bring.json`.

Setup:
- Pool: the singles M-D pool (34 teams), 50 games per opponent, CRN 1.
- Pilots: ours and the opponents' are both `search-d1-allystay`.
- Arms: three per team, 1,700 games each, 51,000 games in total. No failed jobs.
- Run settings: nice 19, 2 concurrent battles.

## Does the doubles bring model transfer? No; fallback to random (rule 1)
Rule 1 was decided before the games. There is no real singles bring data or real singles lab result to fit or check β
against. The value scales also differ between formats, so the doubles β = (3, 3) is not used. The primary singles score
is **blend = 0.5 × own + 0.5 × random bring**.

The sensitivity arm shows why the scale matters. With β = 3, the doubles fit gave sharp brings in doubles. On our singles
scorer's values it gives nearly flat brings: members are brought 32-78% of the time, and leads go 3-49%. Its win rates
sit between own and random: 7-20 points below own, and two thirds of the way to random on average (58-89%). It was not used for
anything.

## Win rates
Wilson 95% CIs are over games. The blend − own CI is clustered by opponent (34). random − own = 2 × (blend − own).

| team | own | random | **blend** | blend − own | beta3 | dead members (our scorer brings < 10%) |
| --- | --- | --- | --- | --- | --- | --- |
| Island 1 Top 1 | 70.3 [68.1, 72.4] | 53.5 | **61.9** | −8.4 [−10.7, −6.1] | 58.5 | Sylveon (0%), Staraptor (0%) |
| Island 1 Top 2 | 72.6 [70.5, 74.7] | 54.6 | **63.6** | −9.0 [−10.7, −7.3] | 56.6 | – |
| Island 1 Top 3 | 61.2 [58.9, 63.5] | 45.5 | **53.4** | −7.9 [−10.2, −5.5] | 50.9 | Zoroark-H (0%), Archaludon (2%) |
| Island 1 Top 4 | 66.3 [64.0, 68.5] | 38.1 | **52.2** | −14.1 [−17.0, −11.2] | 46.5 | Corviknight (0%) |
| Island 1 Top 5 | 74.4 [72.3, 76.4] | 52.8 | **63.6** | −10.8 [−12.6, −9.0] | 60.0 | – |
| Island 2 Top 1 | 76.5 [74.4, 78.4] | 55.4 | **65.9** | −10.6 [−13.0, −8.1] | 63.7 | Greninja (1%), Basculegion (0%) |
| Island 2 Top 2 | 64.8 [62.5, 67.1] | 35.6 | **50.2** | −14.6 [−17.4, −11.8] | 46.2 | Sneasler (3%), Greninja (4%), Zoroark-H (0%) |
| Island 2 Top 3 | 70.0 [67.8, 72.1] | 49.3 | **59.6** | −10.4 [−13.1, −7.6] | 56.8 | Politoed (0%) |
| **Island 2 Top 4 (Takeout)** | 74.9 [72.8, 76.9] | 63.1 | **69.0** | **−5.9 [−8.2, −3.6]** | 67.9 | Primarina (0%), Quaquaval (0%) |
| Island 2 Top 5 | 71.4 [69.2, 73.5] | 43.8 | **57.6** | −13.8 [−16.1, −11.5] | 55.4 | Hippowdon (0%) |

- **Every finalist is bring-fragile** by the protocol's definition: random − own is at least 10 points with a CI
  excluding 0. The drops range from −11.8 [−16.4, −7.2] (Takeout) to −29.2 [−34.8, −23.6] (Island 2 Top 2). These are
  larger than doubles' Island 4 drop (+12.8 under random bring), which is expected: with 3 of 6, half the team sits out.
- **Ranking.** By own: I2T1 > Takeout > I1T5 > I1T2 > I2T5 > I1T1 > I2T3 > I1T4 > I2T2 > I1T3. By blend: **Takeout** >
  I2T1 > I1T2 > I1T5 > I1T1 > I2T3 > I2T5 > I1T3 > I1T4 > I2T2. Spearman(own, blend) = +0.90.
  - Takeout moves from #2 to #1, because it is the least bring-fragile team. On own, I2T1 vs Takeout (76.5 vs 74.9) is
    within the CIs.
  - Island 2 Top 5 drops from #5 to #7. Its 84% held-out figure from Dec 11 came with our bring.
- **Dead members are common in singles:** 18 of 60 members, in 8 of 10 teams. Most are at exactly 0%. With 3 of 6
  brought, a member that is never the scorer's pick plays no part in the sim score. The search had no reason to keep it
  good, and nothing pushed it out.

## Per-member bring / lead rates
Rates are % of 1,700 games.
- **Our scorer:** the own arm.
- **β = 3:** the actual rates under the sensitivity arm.
- **Random arm:** brings every member 50% ± 1.0 points on average, as intended.

| team | members: ours bring/lead (β=3 bring/lead) |
| --- | --- |
| I1T1 | Delphox 28/0 (51/11), Sylveon 0/0 (36/9), Sneasler 96/7 (56/18), Staraptor 0/0 (39/9), Garchomp 92/20 (62/25), Mimikyu 83/73 (55/28) |
| I1T2 | Garchomp 32/3 (44/13), Archaludon 17/6 (42/16), Delphox 17/0 (43/7), Metagross 99/3 (67/21), Primarina 37/1 (46/13), Mimikyu 98/87 (58/29) |
| I1T3 | Mimikyu 94/66 (53/25), Zoroark-H 0/0 (39/5), Volcarona 31/2 (46/11), Starmie 100/2 (70/19), Archaludon 2/1 (43/17), Goodra-H 73/30 (50/23) |
| I1T4 | Mimikyu 98/92 (60/34), Volcarona 50/2 (46/13), Delphox 33/0 (43/9), Scovillain 19/0 (42/10), Metagross 100/6 (69/28), Corviknight 0/0 (40/6) |
| I1T5 | Metagross 100/5 (67/23), Delphox 15/0 (43/7), Garchomp 38/6 (45/17), Primarina 22/1 (44/13), Mimikyu 96/85 (57/27), Feraligatr 29/3 (44/14) |
| I2T1 | Dragonite 100/6 (69/28), Tauros-Paldea-Aqua 42/1 (47/10), Mimikyu 91/90 (62/39), Greninja 1/0 (40/7), Basculegion 0/0 (33/7), Kangaskhan 65/3 (48/9) |
| I2T2 | Volcarona 92/0 (50/15), Sneasler 3/0 (43/8), Mimikyu 100/100 (69/45), Greninja 4/0 (38/9), Starmie 100/0 (66/18), Zoroark-H 0/0 (36/5) |
| I2T3 | Mimikyu 100/99 (74/49), Ninetales-Alola 78/0 (43/7), Politoed 0/0 (38/5), Archaludon 11/0 (44/13), Garchomp 100/1 (63/16), Basculegion 12/0 (37/10) |
| **Takeout** | Primarina 0/0 (36/9), Charizard 100/6 (73/23), Quaquaval 0/0 (33/8), Metagross 51/4 (52/17), Mimikyu 89/86 (58/32), Sneasler 61/4 (48/11) |
| I2T5 | Charizard 100/3 (78/27), Sneasler 12/0 (40/9), Greninja 71/0 (43/9), Hippowdon 0/0 (32/3), Mimikyu 100/96 (64/41), Sylveon 17/0 (42/12) |

- **Mimikyu is on all 10 teams**, and our scorer leads with it in 66-100% of games.
- **Takeout mismatch, not investigated:** the Dec 11 singles note (`results/2026-12-11-singles.md`) says to bring
  "Charizard + Quaquaval + Primarina by default". Today's scorer never brings Quaquaval or Primarina against this pool.
  Its default is Charizard + Mimikyu + Sneasler or Metagross. Either the scorer has changed since, or that note was a
  reading of the sets rather than of the bot.

## Decision (rule 2)
**No singles defaults change.** No real singles outcomes exist, so the pre-registered check (the blend predicts the
real singles lab better) cannot run, and cannot pass.
- Singles searches keep playing our own bring: `+lab<pct>` without an explicit β is a no-op in singles.
- The dead-member flag (under 10%) already applies in singles finalist notes. It stays a flag.
- What would allow the check: at least four of our singles teams with a full real singles lab run, or per-member bring
  counts from real singles reports.

## Caveats
- Random bring is a stand-in, not a model of the real lab. In doubles, the lab's bring was neither ours nor uniform
  (the fitted β = 3 beat uniform out of sample). So the blend here bounds how much a team depends on our bring; it is not a
  prediction of a lab score.
- The 10 teams were selected by the searches on their own-bring scores, so their own-arm numbers carry the usual
  winner's curse. The random and blend numbers do not depend on that selection in the same way, but still carry it.
- 34 opponents: the opponent-clustered CIs are the honest ones.

## Code
- **Singles preview:** `GreedyPolicy._preview_choice` now sets `last_preview` in singles too, with `lead_size` 1 and a
  single-mon `lead_value`. The non-lead-aware lead value is the mean rather than the sum over foes: the argmax is
  unchanged, and the scale is comparable to doubles.
- **Lab-like bring:** `labbring.option_table` handles leads of 1 or 2. `LabBringMixin` is a no-op in singles unless β is
  explicit.
- **Policy suffix:** `+lab<pct>b<beta>` sets an explicit β, for example `+lab100b0` for a uniform random bring.
- **Tracking:** `_Tracking.played` records the species actually sent, leads first. `brought` keeps following our
  scorer's own choice.
- **forced.py:** uses `lead_size`, so a forced bring in singles picks a single lead.
- **Tests:** 4 new in `tests/test_labbring.py`; the full suite passes (366).
