# Long no-species-prior doubles search: 6 islands x 30 generations (2026-12-14)

Branch `noprior-long-mac`, based on `origin/wip/travel-2026-12-11` (master stops at the Dec 9 merges and has no
no-prior config, islands or set sanity). Config `configs/no_species_prior.toml`, unchanged from the Dec 11 run: every legal
species equally likely (`species_prior = "even"`), zero-usage species included with Showdown random-battle sets,
`prior_free_rate = 0.30`, `sane_sets = true`. Reg M-D, M-C stats, pilot `greedy-mt` on both sides.

| | Dec 11 no-prior run | this run |
| --- | --- | --- |
| islands | 1 | **6** (seeds 1-6) |
| generations | 8 | **30** |
| population / offspring / immigrants | 48 / - / - | 48 / 48 / 8 |
| fresh opponents per halving round | | 32 (1 game) |
| search games | 54,144 | **1,175,040** (195,840 per island) |
| held-out pool | seed 9001, 150 x 2 | same pool, same 150 opponents |

Wall time about 5.4 h (46-61 min per island). Every generation was checkpointed; island 3 was interrupted at generation 13
(background time limit) and resumed from the checkpoint in a terminal. **0 failed battle jobs**; 25 battles timed out
once and were replayed (see Known issues).

The bot changed since Dec 11 (Disguise fix and later commits), so the Dec 11 teams were re-scored here as baselines on the
same pool and code: their old 91.0% / 85.7% are now **74.3% / 76.3%**.

## Update: both known issues fixed, re-scored (same 150 opponents x 2, fresh games, fixed bot `greedy-mt-10e205a7d5`)

The Illusion fix (suspicion scaled by the chance the Zoroark was brought, 0 once the whole bring has been seen without
it) and the bare-name lookup fix are on this branch with regression tests (338 tests pass). Every team below was re-played
on the same held-out opponents with the fixed bot; none of these games were used to select anything.

| team | before (selected on these games) | **fixed bot, fresh** | 95% CI | paired vs Dec 11 Top 3 |
| --- | --- | --- | --- | --- |
| Island 2 Top 1 + Serperior (for Cryogonal) | 81.3% | **80.0%** | 75.1-84.1 | |
| Dec 11 no-prior Top 3 | 76.3% | **78.7%** | 73.7-82.9 | |
| Island 2 Top 1 | 79.3% | **78.0%** | 73.0-82.3 | -0.7 [-8.0, +6.6] |
| Island 6 Top 4 | 79.0% | **76.7%** | 71.6-81.1 | -2.0 [-9.5, +5.5] |
| Island 5 Top 4 | 77.3% | **76.0%** | 70.9-80.5 | -2.7 [-9.9, +4.6] |
| Island 4 Top 1 | 79.0% | **75.0%** | 69.8-79.6 | -3.7 [-10.9, +3.5] |
| Dec 11 no-prior Top 1 | 74.3% | **74.3%** | 69.1-78.9 | |
| Island 3 Top 4 | 78.3% | **72.0%** | 66.7-76.8 | -6.7 [-14.2, +0.8] |
| Island 1 Top 4 (Zoroark) | 77.7% | **71.0%** | 65.6-75.8 | -7.7 [-15.3, -0.0] |
| Island 1 Top 4 + Corviknight | 64.0% | **63.7%** | 58.1-68.9 | |
| Sand | 61.0% | **61.7%** | 56.1-67.0 | |
| Pest Control | 55.0% | **55.0%** | 49.3-60.5 | |

- **Island 1's Zoroark edge shrank from +13.7 to +7.3** [+0.0, +14.7] over Corviknight (paired): what is left is the
  legitimate early-game hedge (a Zoroark on the sheet is brought 4/6 of the time) and Corviknight being a worse sixth.
  Island 1's best falls 6.7 points (per-opponent old vs new: -6.7 +- 6.0).
- **Nothing else leaned on the gap.** Only 1 of the 150 held-out opponents has an Illusion user, so for a team without
  Zoroark the fix changes the bot's decisions in at most that one matchup; the fixed and old code are otherwise identical.
  The other top teams moved -1.3 to -6.3 (per-opponent intervals all include 0; mean -3.0), which is the best-of-30
  selection optimism expected above, not the fix; the unselected teams (Dec 11, Sand, Pest Control) moved +2.3, 0.0,
  +0.7, 0.0. Island 3 (-6.3 +- 6.2) is the biggest mover and has no Zoroark.
- **Corrected picture: the new teams are level with the Dec 11 team, now slightly below it on average** (paired deltas
  -0.7 to -6.7, all intervals but island 1's include 0). The best new team is island 2's, and with Serperior in the dead
  Cryogonal slot it is the top score on the fixed bot (80.0%; +2.0 [-4.1, +8.1] over the original, still not significant).
- All still beat Sand clearly (+10 to +16 points, paired intervals above 0).
- No tracebacks in the 3,600 re-score games (the stalls came from the regional-forme bug or the rarer issues below).

These are the numbers to hand to the real-team pools. Teams are in `my_teams.txt` under `Search No Prior Long` (their
names still carry the pre-fix rates).

## Top 5 teams before the fixes (held-out, 150 opponents x 2, 95% Wilson CI)

`search-merge` ranks the 30 finalists (5 per island) on the shared held-out pool. The top 5 come from five different
islands, each its own core; the top of a 30-way list carries a best-of-30 optimism (about +2-3 points).

| # | team | held-out | 95% CI | Megas | vs Dec 11 Top 3, paired |
| --- | --- | --- | --- | --- | --- |
| 1 | **Island 2 Top 1**: Milotic, Slowbro-Galar, Baxcalibur, Cryogonal, Ceruledge, Annihilape | **79.3%** | 74.4-83.5 | 0 | +3.0 [-4.3, +10.3] |
| 2 | **Island 4 Top 1**: Mega Salamence, Snorlax, Sneasler, Volcarona, Tyranitar, Sylveon | 79.0% | 74.0-83.2 | 1 | +2.7 [-4.8, +10.1] |
| 3 | **Island 6 Top 4**: Mega Floette-Eternal, Mimikyu, Ceruledge, Gyarados, Glalie, Watchog | 79.0% | 74.0-83.2 | 1 | +2.7 [-4.1, +9.4] |
| 4 | **Island 3 Top 4**: Mega Dragonite, Weavile, Tinkaton, Cinderace, Vaporeon, Pincurchin | 78.3% | 73.3-82.6 | 1 | +2.0 [-4.9, +8.9] |
| 5 | Island 1 Top 4: Mega Pyroar, Baxcalibur, Primarina, Heatran, Ninetales, Zoroark | 77.7% | 72.6-82.0 | 1 | +1.3 [-6.4, +9.0] |
| 5' | Island 5 Top 4: Mega Tyranitar, Mimikyu, Milotic, Tinkaton, Glimmora, Arcanine-Hisui | 77.3% | 72.3-81.7 | 1 | +1.0 [-6.4, +8.4] |
| | Dec 11 no-prior Top 3 (Tyranitar, Mimikyu, Zoroark-H, Mamoswine, Empoleon, Mega Charizard Y) | 76.3% | 71.2-80.8 | 1 | |
| | Dec 11 no-prior Top 1 | 74.3% | 69.1-78.9 | 1 | |
| | Sand | 61.0% | 55.4-66.3 | 2 | |
| | Pest Control | 55.0% | 49.3-60.5 | 3 | |

- **Versus the Dec 11 no-prior team: level, not better.** Every top-5 team is 1-3 points above Dec 11 Top 3 and 3-5 above
  Dec 11 Top 1, but all paired intervals (per opponent, same 150 opponents) include 0. Four times the generations and six
  islands found *more* teams at that level, with different cores, not a stronger one.
- **All of them beat both baselines clearly**: +16 to +18 points over Sand, paired intervals far above 0.
- **#5 is inflated by a bot gap** (next section): island 1's team scores 69.0% when the opposing bot's Illusion model is
  off. Read island 5's team (77.3%, no Zoroark) as the honest #5.
- No Mega or one Mega: the best team uses none, the rest one.
- Exploit check (each island's top 2 vs the four bot variants, 60 opponents x 2, about +-8 points per cell): the top
  four stay within 69-86% against every variant, with no variant collapsing any of them (island 4's Top 1 is 69-78%,
  lowest vs the protective bot). Battle logs (12 games per team) are in each island's `logs/`; I did not read them
  turn by turn for this note.

Sheets are in `my_teams.txt` under `Search No Prior Long` (island, generation and held-out rate in the names).

### Ablation of each island's top team (held-out, paired 95% CI; pulling weight = CI above 0)

- Island 2 Top 1: **Ceruledge +13.3** [+5.9, +20.7], **Annihilape +9.7** [+2.3, +17.0]; the rest swappable; Slowbro-Galar
  -5.7 [-12.1, +0.8] (its best swap, Froslass, scored 85.0%; worth a re-test).
- Island 4 Top 1: **Salamence +21.7**, **Snorlax +10.3**, **Sylveon +9.7**; Sneasler, Volcarona, Tyranitar swappable.
- Island 6 Top 4: **Gyarados +15.0**, Mimikyu, Ceruledge and Floette-Eternal +7.7 each (all above 0); Watchog and Glalie swappable.
- Island 3 Top 4: **Dragonite +27.7**, **Tinkaton +9.3**; the rest swappable.
- Island 5 Top 4: **Mimikyu +11.7**, **Milotic +11.3**, **Tyranitar +9.3**.
- Island 1 Top 4: **Heatran +16.0**, **Pyroar +12.0**, **Primarina +7.7**.

## Dead-slot fill (5 members fixed, best filler for the sixth)

Each island's best team with a member brought in under 10% of its search games had that slot refilled
(`benchmarks/slot_fill.py`): 44 candidates per team (32 member mutations drawn exactly like the search draws them, plus
12 usage x teammate-lift picks), successive halving on fresh opponents (64, then the top 8 and the original on 160 more),
and only the single winner re-scored on the same 150 held-out opponents, paired with the original. Islands 4 and 5's
best teams have no dead slot (lowest bring rates 26% and 32%) and were left alone. Island 2's team has two (Cryogonal 2.6%,
Slowbro-Galar 6.2%); the lower one was filled.

| team | dead slot (bring rate) | best filler (source) | held-out filled | original | paired delta |
| --- | --- | --- | --- | --- | --- |
| Island 1 Top 4 | Zoroark (0.4%) | Corviknight (search prior) | 64.0% | 77.7% | **-13.7** [-21.4, -5.9] |
| Island 2 Top 1 | Cryogonal (2.6%) | Serperior (search prior) | **81.3%** | 79.3% | +2.0 [-4.1, +8.1] |
| Island 3 Top 4 | Pincurchin (2.1%) | Sylveon (search prior) | 73.3% | 78.3% | -5.0 [-11.3, +1.3] |
| Island 6 Top 4 | Watchog (0.8%) | Milotic (usage x lift) | 74.3% | 79.0% | -4.7 [-11.3, +2.0] |

- **No filler is a clear improvement.** Island 2 + Serperior is the only positive one (+2.0, CI includes 0); it is saved
  as a variant. The others lose 5-14 points.
- **Dead slots aren't free**: a member that is never brought still shapes team preview. A filler our own bring scorer likes
  gets brought instead of a better member, and the opposing bot plans against the full open sheet. The selection stage
  liked every winner (e.g. Corviknight 74.1% vs the original's 73.7% over 224 games), so part of the gap is the usual
  winner's curse.
- **Island 1's Zoroark was worth 13.7 points only through a bot gap.** With the opposing bot's Illusion model switched off
  for both bots (`benchmarks/illusion_gap.py`, a fresh 150 x 2 run), the Zoroark team and the Corviknight team score
  **69.0% each**. With it on, 77.7% vs 64.0%. `BattleView._find_illusion` keeps a 1/3 chance that each of our active
  Pokémon is a hidden Zoroark all game, even after all four brought members have been seen, so an unbrought Zoroark
  quietly degrades the opponent's targeting. A human with open sheets would stop suspecting it once four non-Zoroark
  Pokémon are out. Every island 1 finalist carries this dead Zoroark: the search found and kept the exploit. The Dec 11
  teams (Zoroark-Hisui brought about a third of the time) don't depend on it: 78.3% / 75.7% with the model off vs
  74.3% / 76.3% on. Off and on are separate samples, so teams without Zoroark also move by up to +-5 points; the
  within-run comparison (Zoroark vs Corviknight: +13.7 on, 0.0 off) is the evidence. Fixed since (see the update at the top): +7.3 on the fixed bot.

## Pair synergy

`python -m teamfinder synergy data/runs/noprior-long --logs <the two Dec 9 runs>`: 10,378 teams and 1,175,140 games from
the six island checkpoints (every team the search evaluated) plus 100 logged games from the two Dec 9 Normal-mode runs.
The Dec 11 run's checkpoints and logs are on another machine and are not included.

Method: an additive logistic model with one effect per species (ridge-penalised) gives each species' individual effect
with its teammates held fixed; a pair's predicted rate is that model's mean prediction on the pair's own teams, and
lift = observed - predicted, with a team-clustered 95% CI. Plain per-species averages were tried first and rejected: one
strong pair inflates every species it shares teams with, and on planted test data 78% of unrelated pairs came out
"significant". Lifts are conservative (on test data a planted +25-point pair shows as about +7). "n >= 30" counts teams.

Top 20 pairs, n >= 30 teams:

| pair | teams | games | observed | predicted | lift | 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| Dragonite + Simipour | 42 | 4,352 | 75.4% | 70.5% | +4.9 | +1.2, +8.6 |
| Pincurchin + Simipour | 39 | 4,256 | 74.9% | 70.1% | +4.8 | +1.0, +8.6 |
| Simipour + Tinkaton | 44 | 4,416 | 74.2% | 69.5% | +4.7 | +1.1, +8.4 |
| Latias + Simipour | 38 | 4,096 | 75.2% | 70.7% | +4.5 | +0.6, +8.4 |
| Simipour + Vaporeon | 38 | 4,128 | 75.1% | 70.9% | +4.3 | +0.4, +8.2 |
| Mimikyu + Toxapex | 30 | 3,168 | 70.0% | 65.9% | +4.1 | -1.3, +9.4 |
| Milotic + Toxapex | 30 | 3,168 | 69.3% | 65.3% | +4.1 | -1.3, +9.4 |
| Arcanine-Hisui + Slowbro-Galar | 47 | 8,672 | 68.4% | 64.5% | +3.9 | +1.1, +6.8 |
| Cryogonal + Glimmora | 37 | 4,576 | 74.5% | 70.7% | +3.8 | +0.8, +6.8 |
| Farfetch’d + Meganium | 36 | 6,464 | 67.1% | 63.4% | +3.7 | +0.3, +7.1 |
| Annihilape + Glimmora | 39 | 4,864 | 74.9% | 71.3% | +3.7 | +0.8, +6.5 |
| Glimmora + Slowbro-Galar | 35 | 4,704 | 74.9% | 71.3% | +3.6 | +0.6, +6.5 |
| Delphox + Meganium | 62 | 9,984 | 68.3% | 64.7% | +3.6 | +1.1, +6.0 |
| Baxcalibur + Toxapex | 41 | 5,408 | 69.2% | 65.7% | +3.5 | +0.1, +6.9 |
| Arcanine-Hisui + Meganium | 61 | 9,920 | 68.4% | 65.0% | +3.4 | +1.0, +5.8 |
| Pyroar + Toxapex | 37 | 5,248 | 69.4% | 66.0% | +3.4 | -0.1, +6.9 |
| Venusaur + Vileplume | 50 | 8,416 | 58.6% | 55.4% | +3.2 | +1.2, +5.1 |
| Regirock + Sylveon | 36 | 6,464 | 61.7% | 58.6% | +3.2 | +0.7, +5.6 |
| Meganium + Slowbro-Galar | 50 | 8,960 | 67.5% | 64.5% | +3.0 | +0.5, +5.5 |
| Ceruledge + Glimmora | 42 | 4,928 | 74.0% | 71.0% | +3.0 | +0.2, +5.9 |

**Which top-20 pairs appear in more than one island's finalists? None.** Each is carried by a single island's lineage
(island 3 for all five Simipour pairs, island 6 for the Meganium pairs, island 2 for Glimmora's, island 1 for Toxapex's),
and most occur in only that island's search records. Several are not in any finalist at all.

| pair | lift | islands with it in finalists (count of 5) | teams per island during search |
| --- | --- | --- | --- |
| Dragonite + Simipour | +4.9 | 3 (4) | 3: 42 |
| Pincurchin + Simipour | +4.8 | 3 (4) | 3: 39 |
| Simipour + Tinkaton | +4.7 | 3 (4) | 3: 40, 5: 3, 6: 1 |
| Latias + Simipour | +4.5 | 3 (3) | 3: 38 |
| Simipour + Vaporeon | +4.3 | 3 (4) | 1: 1, 3: 37 |
| Mimikyu + Toxapex | +4.1 | none | 1: 23, 3: 1, 5: 3, 6: 3 |
| Milotic + Toxapex | +4.1 | none | 1: 26, 2: 3, 6: 1 |
| Arcanine-Hisui + Slowbro-Galar | +3.9 | 6 (1) | 5: 1, 6: 46 |
| Cryogonal + Glimmora | +3.8 | 2 (2) | 2: 36, 3: 1 |
| Farfetch’d + Meganium | +3.7 | none | 6: 36 |
| Annihilape + Glimmora | +3.7 | 2 (2) | 2: 38, 5: 1 |
| Glimmora + Slowbro-Galar | +3.6 | 2 (2) | 2: 34, 6: 1 |
| Delphox + Meganium | +3.6 | 6 (1) | 3: 1, 4: 1, 6: 60 |
| Baxcalibur + Toxapex | +3.5 | none | 1: 38, 2: 3 |
| Arcanine-Hisui + Meganium | +3.4 | 6 (1) | 5: 5, 6: 56 |
| Pyroar + Toxapex | +3.4 | none | 1: 35, 2: 1, 3: 1 |
| Venusaur + Vileplume | +3.2 | none | 1: 1, 2: 49 |
| Regirock + Sylveon | +3.2 | none | 1: 1, 2: 9, 4: 22, 5: 4 |
| Meganium + Slowbro-Galar | +3.0 | 6 (1) | 2: 2, 6: 48 |
| Ceruledge + Glimmora | +3.0 | 2 (2) | 1: 1, 2: 37, 3: 1, 5: 1, 6: 2 |

How to read this:
- The lifts are real within those lineages (CIs above 0 for 17 of 20) but **none generalises across islands**, and the
  members are often weak fillers (Simipour, Farfetch'd, Pincurchin, Toxapex) whose teams did better than their individual
  effects predict. The model can't separate "this pair works" from "this one strong lineage carries both".
  Treat these as leads to test (e.g. put a pair into an unrelated team and re-score), not as findings.
- Search records over-weight good lineages (successive halving gives survivors more games), and near-copy teams count as
  separate teams, so the intervals are somewhat optimistic.
- Species that do recur across islands' finalists: Milotic and Arcanine-Hisui (3 islands each); Baxcalibur, Ceruledge,
  Mimikyu, Tyranitar, Tinkaton, Glimmora, Gyarados, Slowbro-Galar, Froslass, Weavile, Ninetales-Alola, Zoroark (2 each).
  The Dec 11 core's Tyranitar + Mimikyu reappears in island 5's best team.

## Convergence

Each island fell from 129-160 species in generation 1 to 13-29 by generation 30 (2-6 cores). Islands 1, 2 and 5 were down
to 2-3 cores by generation 20, so their last 10 generations mostly tuned one core. Islands were what produced breadth.
A diversity penalty (`--diversity-penalty 0.04`) would keep more cores alive inside each island.

## Known issues (details in teamfinder/README.md, "Known issues")

- Fixed on this branch: the regional-forme lookup (base-species fallback for bare identifiers, no team-text change) and
  the Illusion weight (scaled by P(brought), 0 once the bring is fully seen). See the update at the top.
- Still open: a rare `showteam` IndexError (6 in 1.2M games; not the naming issue, cause unknown) and a `side_end`
  Tailwind KeyError (4). Both stall the battle, which is then replayed.

## Files

- Run: `data/runs/noprior-long/island{1..6}of6/` (checkpoint, finalists, held-out, ablation, exploit check, logs), the
  island logs, `run_islands.sh`, `synergy.md`, `pairs_across.md`, `slot_fill.json`, `slot_filled.txt` (gitignored).
- Code: `teamfinder/synergy.py` + `teamfinder synergy`, `benchmarks/slot_fill.py`, `benchmarks/illusion_gap.py`;
  fixes in `teamfinder/bot/rules.py`, `teamfinder/bot/state.py`, `teamfinder/battle.py`; re-score in
  `data/runs/noprior-long/rescore_fixed.{py,log,json}` and `old_vs_new.py`.
