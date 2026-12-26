# Are the flagged "rarely mattered" items replaceable? Ablation of 16 flagged items (2026-12-12)

Pre-registered in `benchmarks/preregistered/item_ablation_protocol.md` (commit 6be0c2b), cases and alternatives in `item_ablation_cases.json`. Base team vs the team with one item swapped for the
rule-chosen alternative (most-used legal item of the species in the usage prior, else Sitrus Berry / Leftovers), pilot `search-d1-allystay` vs greedy, the same 12 opponents as the diagnostic,
100 games per opponent per arm (1,200 games per arm, 28,800 games total), paired by opponent, nice 19, 2 workers. The only change to the script after the commit was a crash fix
(`asyncio.run` inside `evaluate_sync`). Data: `data/2026-12-12/item-ablation2.json.gz`.

Verdict per case from the 95% t interval (11 df) of the per-opponent differences (swapped minus base): "item matters" if the whole interval is below 0, "alt better" if above 0, else "replaceable (alt not worse)".

| team | member | item -> alternative | base | alt | diff (95% CI) | verdict |
|---|---|---|---|---|---|---|
| Off-meta Top 1 (g8-18) (41.0 | Rillaboom | Miracle Seed -> Life Orb | 30.1% | 30.6% | +0.5 [-5.6, +6.6] | replaceable (alt not worse) |
| Off-meta Top 1 (g8-18) (41.0 | Meowscarada | Expert Belt -> Focus Sash | 30.1% | 29.4% | -0.7 [-6.9, +5.6] | replaceable (alt not worse) |
| Off-meta Top 2 (g8-32) (36.0 | Whimsicott | Fairy Feather -> Occa Berry | 27.1% | 27.3% | +0.2 [-4.1, +4.6] | replaceable (alt not worse) |
| Off-meta Top 2 (g8-32) (36.0 | Rillaboom | Miracle Seed -> Life Orb | 27.1% | 28.8% | +1.7 [-3.4, +6.9] | replaceable (alt not worse) |
| Off-meta Top 3 (g8-92) (32.0 | Sinistcha-Masterpiece Choice | Scarf -> Leftovers | 21.8% | 22.1% | +0.3 [-3.9, +4.6] | replaceable (alt not worse) |
| Off-meta Top 3 (g8-92) (32.0 | Whimsicott | Fairy Feather -> Occa Berry | 21.8% | 22.6% | +0.8 [-3.4, +5.1] | replaceable (alt not worse) |
| Off-meta Top 3 (g8-92) (32.0 | Rillaboom | Miracle Seed -> Life Orb | 21.8% | 22.7% | +0.9 [-2.9, +4.8] | replaceable (alt not worse) |
| Off-meta Top 4 (g8-58) (38.0 | Rillaboom | Miracle Seed -> Occa Berry | 36.0% | 35.8% | -0.3 [-7.3, +6.8] | replaceable (alt not worse) |
| Off-meta Top 4 (g8-58) (38.0 | Virizion | Expert Belt -> Sitrus Berry | 36.0% | 36.5% | +0.5 [-4.9, +5.9] | replaceable (alt not worse) |
| Off-meta Top 5 (g5-80) (36.7 | Sinistcha-Masterpiece Choice | Scarf -> Sitrus Berry | 21.8% | 22.7% | +0.8 [-3.2, +4.9] | replaceable (alt not worse) |
| Off-meta Top 5 (g5-80) (36.7 | Meowscarada | Expert Belt -> Miracle Seed | 21.8% | 20.8% | -1.0 [-5.1, +3.1] | replaceable (alt not worse) |
| Island 2 Top 1 (g6-36) (19-o | Kangaskhan | Silk Scarf -> Focus Sash | 64.7% | 61.0% | -3.7 [-8.9, +1.6] | replaceable (alt not worse) |
| Island 2 Top 2 (g4-22) (19-o | Volcarona | Lum Berry -> Choice Scarf | 59.2% | 64.8% | +5.7 [+0.3, +11.0] | alt better |
| Island 2 Top 2 (g4-22) (19-o | Sneasler | Mirror Herb -> Air Balloon | 59.2% | 58.8% | -0.3 [-8.4, +7.8] | replaceable (alt not worse) |
| Island 2 Top 5 (g6-68) (19-o | Sneasler | Normal Gem -> Air Balloon | 68.8% | 71.2% | +2.3 [-0.4, +5.1] | replaceable (alt not worse) |
| Island 2 Top 5 (g6-68) (19-o | Sylveon | Fairy Feather -> Sitrus Berry | 68.8% | 70.2% | +1.3 [-1.5, +4.2] | replaceable (alt not worse) |

pooled over 16 cases: +0.58 [-0.44, +1.60] (t interval over cases)

## Against the pre-registered rule
- Pooled mean of the 16 case differences: **+0.58 [-0.44, +1.60]**. The lower bound (-0.44) is above the -1.0 bar.
- Cases where the item matters (whole interval below 0): **0 of 16** (limit: 2).
- So the ablations **back up** the flags: swapping a rarely-mattering item for a usage-prior alternative costs nothing measurable in this sample.

## Reading it honestly
- Each case's interval is wide (about +-3 to +-8 points), so a single case only rules out big losses. The claim rests on the pooled interval over 16 cases (lower bound -0.44) and on no case being clearly worse.
  The cases of one team share a base arm, and the 16 case differences are treated as independent in the pooled interval, which slightly understates the width.
- One case is clearly positive: Volcarona Lum Berry -> Choice Scarf, +5.7 [+0.3, +11.0]. With 16 cases, one lower bound just above 0 is about what chance produces, so it is not evidence by itself.
- The largest negative case is Kangaskhan Silk Scarf -> Focus Sash, -3.7 [-8.9, +1.6] (singles). A Silk Scarf on a Normal-type STAB attacker (Return / Double-Edge) is the kind of small damage boost the KO-only rule undercounts, and this is the case to watch.
- The flags and the ablations use the same teams and opponents, and the alternatives are usage-prior items chosen by rule, not the best possible items. This tests "is it replaceable", not "which item is best".
- Doubles cases are all Mono Grass Off-meta teams (win rates 21-36%), so they are low-signal; the singles cases are on stronger teams.
