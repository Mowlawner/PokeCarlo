# Item 5: item-activation diagnostic, rare-item mutation, ablation check (2026-12-11)

A diagnostic only: it decides which items the search mutates first and is **not part of any score**.

## What it measures (`teamfinder/itemuse.py`, tests `tests/test_itemuse.py`)

`ItemObserver` reads each game's protocol and says, per member, whether its held item did something that game:
- *logged* effects: Life Orb recoil, Leftovers / Black Sludge / Shell Bell heals, Rocky Helmet, every consumed berry, Sash, gem, herb, Air Balloon, Weakness Policy, `item: X` in -activate/-block messages (a knocked-off or stolen item does not count);
- *passive items derived from play*: Choice items (the holder moved), a Mega stone (the holder Mega Evolved, so it measures "was this the designated Mega"), Expert Belt (landed a super effective hit), type boosters (used a damaging move of the type),
  Assault Vest (took a special hit), Eviolite (took a hit);
- *unobservable*, reported as such and never treated as rare: Light Clay, Wide Lens, Big Root, Covert Cloak, ... and any set with Illusion (the protocol shows the disguise's name).
Showdown labels an un-nicknamed forme by its base species ("Zoroark" for Zoroark-Hisui), which the matcher handles.

Plumbing: `GameResult.fired_a`, `JobResult.fired`, `Record.fired`; the search notes (`finalist_notes.json`) now carry `item_fire_rate` per member beside `bring_rate`.
Search flags (both default off): `--item-threshold T` mutates first the observable, non-Mega-stone items that fired in fewer than T of the games their holder was brought (needs 24 brought games), and
`--item-focus P` (default 0.5) is the chance an offspring of such a parent mutates one of those items (kind "item" on those slots; applied only when the parent has no dead slots). A 3-generation smoke search (`--item-threshold 0.5 --item-focus 0.9`) ran
cleanly and logged "mutate rare item ..." origins (e.g. Gogoat Focus Sash, Simisage Mental Herb, Torterra Yache Berry). All 305 tests pass.

## Activation per team (7 teams, 12 Battle Lab opponents x 40 games, pilot `search-d1-allystay` vs greedy; `results/data/2026-12-11/item-activation.json`)

| team | member | item | brought | item did something in |
|---|---|---|---|---|
| No prior Top 1 | Tyranitar | Shuca Berry | 100% | **0.8%** |
| | Mimikyu | Life Orb | 100% | 89% |
| | Empoleon | Chople Berry | 80% | **7.0%** |
| | Mamoswine | Leftovers | 3% | 15% (few games) |
| | Charizard | Charizardite Y | 100% | 90% (designated Mega) |
| | Zoroark-Hisui | Choice Scarf | 17% | unobservable (Illusion) |
| No prior Top 2, Top 3 | Tyranitar / Empoleon | Shuca / Chople Berry | 100% / 81% | 0.8-2.7% / 4.6-9.3% |
| Sand | Excadrill | Focus Sash | 83% | 24% |
| | Sinistcha | Rocky Helmet | 91% | 43% |
| | Milotic | Sitrus Berry | 27% | 68% |
| Pest Control | Clefable | Sitrus Berry | 100% | 54% |
| | Empoleon | Leftovers | 39% | 68% |
| | Pinsir | Pinsirite | 30% | 0% (Mega goes to another member) |
| Mono-Grass 3 Top 1 | Meowscarada | Focus Sash | 90% | 27% |
| | Rillaboom | Miracle Seed | 100% | 54% |
| | Appletun | Hard Stone | 10% | 0% (no Rock move used) |
| Mono-Grass off-meta Top 1 | Meowscarada | Expert Belt | 79% | 30% |

The two Resist berries on the no-prior team are the clear rarely-triggered items (a Shuca Berry needs a Ground hit, a Chople Berry a Fighting hit). Mega stone rows read "was this member the designated Mega" and are skipped by the search.

## Ablation: is a rarely-fired item worth less? (item -> none, 12 lab opponents x 300 games = 3,600 per cell, CRN, same games for base and ablated team, `item-ablation.json`)

| team | member | item | fired in | win rate with / without | item worth (points, 95% CI half-width) |
|---|---|---|---|---|---|
| No prior Top 1 | Mimikyu | Life Orb | 88% | 76.3 / 70.4 | **+5.9 ± 2.0** |
| Sand | Excadrill | Focus Sash | 23% | 72.6 / 68.4 | **+4.1 ± 2.1** |
| Pest Control | Clefable | Sitrus Berry | 56% | 63.6 / 60.6 | +3.0 ± 2.2 |
| No prior Top 1 | Empoleon | Chople Berry | 8% | 76.3 / 74.7 | +1.6 ± 2.0 |
| Sand | Sinistcha | Rocky Helmet | 43% | 72.6 / 70.9 | +1.6 ± 2.1 |
| Mono-Grass 3 Top 1 | Meowscarada | Focus Sash | 28% | 28.2 / 26.7 | +1.5 ± 2.1 |
| Pest Control | Empoleon | Leftovers | 67% | 63.6 / 62.2 | +1.3 ± 2.2 |
| Sand | Milotic | Sitrus Berry | 64% | 72.6 / 71.8 | +0.8 ± 2.1 |
| Mono-Grass 3 Top 1 | Rillaboom | Miracle Seed | 52% | 28.2 / 29.3 | -1.2 ± 2.1 |
| No prior Top 1 | Tyranitar | Shuca Berry | 2% | 76.3 / 77.3 | -1.0 ± 1.9 |

(Rates in this table are from the first activation run, 480 games; they differ by a few points from the final table above.) Only the first two intervals exclude 0.

**What it supports and what it does not.** The two most rarely-fired items (Shuca 2%, Chople 8%) are worth nothing within noise, which supports giving them a mutation first. But the activation rate is a weak predictor across items:
Spearman rho of rate vs worth is **0.19** (n = 10), and 0.42 when the rate is weighted by how often the holder is brought; neither is distinguishable from 0 with 10 items. Two reasons it is weak:
- **Rare is not worthless.** Focus Sash fires in about a quarter of games and is worth +4.1 on Excadrill: it matters exactly in the games where it fires.
- **Fired is not valuable.** Miracle Seed counts as active whenever Rillaboom uses a Grass move (about half the games) yet removing it costs nothing (-1.2 ± 2.1); passive stat boosters are over-credited.
Each interval is about ±2 points, so differences between items of 1-2 points are not resolved at this sample size.

## Recommendation
Use `--item-threshold 0.05` (or lower) as a cheap screen for dead items (resist berries, unused type boosters): the ablation says those are safe to replace. Do not read the activation rate as an item's value, and keep it out of the score.
Not run: a real search with the flag against one without it (that is the test of whether the targeting finds better items; it needs the multi-hour run).

## A/B: rare-item mutation on vs off (mono-Grass, small search)

Same seed (4242), same budget, nice 19, 2 workers. Population 16, offspring 24, 3 immigrants, 5 generations, 12 opponents per round, 2 games, held-out 60 opponents x 2 games (seed 9001). `ab-off`: defaults. `ab-on`: `--item-threshold 0.5 --item-focus 0.5`. Run dirs `data/runs/*-ab-off|ab-on` (gitignored); about 5 minutes each.

| arm | best finalist (held-out) | finalists, held-out (n=120 each) |
|---|---|---|
| off | 35.8% [27.8, 44.7] | 35.8, 35.8, 35.0, 28.3, 19.2 |
| on | 33.3% [25.5, 42.2] | 33.3, 29.2, 28.3, 23.3, 18.3 |

Baselines on the same pool: Sand 60.8% [51.9, 69.1], Pest Control 51.7% [42.8, 60.4]. No finalist in either arm beats them.

Reading: **no difference**. The best finalists differ by 2.5 points with overlapping intervals, and the on-arm finalist set is slightly lower. This is one seed and a tiny search (the held-out intervals are about +-9 points), so it can neither show a gain nor rule out a small one. The on-arm search mutated rare items as designed but also converged on a different (Scovillain/Chesnaught) core, so the runs diverge for reasons beyond the items; the off-arm used the same seed but the random stream shifts once the first rare-item mutation fires. The held-out pool also overlaps the search's selection only in the sense that finalists were picked by search score, so these numbers carry the usual winner's-curse optimism (it does not matter for an equal-or-worse result). Conclusion: the flag stays off by default; a real test needs several seeds per arm.
