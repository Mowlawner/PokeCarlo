# Pre-registration: no-prior-long island teams on the pkmn pools, written 2026-12-14 before any game

## Source and bot code (amended 2026-12-14 before any result; the first attempt was stopped after seconds and discarded)
`origin/noprior-long-mac` at `7d992f4` (the Mac's 6-island x 30-generation no-prior run). It has since been merged into `feature/pkmn-teams-opponents` on the remote (b810b97, by the user); this
branch is rebased on that, so **the Illusion and regional-forme bare-name fixes are in the bot used here**, and so are the Mac's `my_teams.txt` entries. The team sheets are still read from
`benchmarks/preregistered/noprior_long_teams.txt` (frozen copy). The 11 baselines' M-C-pool numbers were played before that merge, with the older bot (the fixes touch only Illusion and regional-forme lookups).
Also merged since: a real Battle Lab run of team **1b (Island 2 + Serperior): 532-667-1 = 44.3%** (`results/2026-12-14-lab-1b.md`). It is a fifth calibration point and is not a candidate for a new lab run.

## Teams (each island's best finalist; slot-fill applied where the Mac's own note found it better)
Island 1 Top 4 (Zoroark, no fill: the Corviknight fill lost 13.7), Island 2 Top 1 **with Serperior** (the only fill that helped, +2.0) and, for reference, Island 2 Top 1 without it, Island 3 Top 4, Island 4 Top 1, Island 5 Top 4, Island 6 Top 4.
Seven sheets, as named under `Search No Prior Long` on that branch. Islands 3 and 6's fills lost and are not scored. The 11 teams of `results/2026-12-14-strong-opponents.md` are the baselines.
M-C legality (Showdown validator, checked before play): **Island 2 Top 1 original fails ("Cryogonal is banned"), Island 1 Top 4 fails ("Heatran is banned")**; the other five are M-C legal.

## Games
Pilot `search-d1-allystay` vs the same policy, CRN 1, 720 games per team per pool (180 opponents x 4 games).
- **pkmn doubles M-C pool** (180 frozen teams, `doubles-mc`): the 7 new teams are played now (the two illegal ones in `doubles-md` rules, flagged); the 11 baselines reuse `pkmn_rescore_strong.json` (same pool, policy, CRN, games).
- **pkmn doubles M-D pool** (180 frozen teams, `doubles-md`): all 18 teams are played now (the 11 baselines have no M-D-pool strong run yet).

## Report
One table ranked by the M-C pool rate (the Battle Lab is M-C), with Wilson 95% CIs on games, the M-D pool rate and CI beside it, flags for M-C-illegal teams. Selection optimism: the island teams were selected best-of-30 on a different (generated) pool, not on these pools; the Dec 11 teams were selected on earlier pools. The CIs are over games; opponents are fixed, so they understate team-to-team uncertainty somewhat.

## Which teams are most worth a real Battle Lab run (rule fixed now)
Known calibration: with strong opponents the pkmn M-C pool ran **+9.8 points high** against the four real results (mean absolute error 12.1; Search/Top 1 was +25 high, so the bias is team-dependent). With 1b's real 44.3% added (five real points: no-prior Top 1, Search/Top 1, Anti25, Glimmora, 1b) the offset and band are recomputed from this run's own M-C-pool numbers: predicted real = M-C pool rate - (mean bias over the five), band = their mean absolute error; not a CI.
1. Candidates: M-C legal teams without a real lab result (the 4 legal new teams other than 1b, plus no-prior Top 2-4, Sand, Pest Control).
2. Eligible if the M-C pool rate is at least the Dec 11 no-prior Top 1's strong rate (62.2) minus 3. Teams that lean on the Illusion model gap are not eligible (Island 1 is M-C illegal anyway).
3. Pick the highest-ranked eligible team; each further pick (at most 3 in all) must bring a different Mega (or none vs one) and share at most 3 species with the picks already made. If fewer than 2 are eligible, say so.
4. Differences under about 3 points are ties (CI half-width is about 3.5); a tie is broken by the M-D pool rate, then by the smaller drop from M-C to M-D.
This only ranks which runs are worth the lab's time; it predicts no lab result and changes no default.
