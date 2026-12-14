# pkmn/teams as an opponent source: import report (2026-12-14)

Source: https://github.com/pkmn/teams at commit `505a835ee5b64f20ac28ef12a2775d6c43e5da8d` (commit date 2026-12-14T11:32:01+00:00); fetched 2026-12-14 into `vendor/pkmn-teams` (gitignored). Folders were listed from the checkout itself (not the README table). Every folder holds a `README.md` (a table of its teams), which is not a team and is skipped.

Teams are opponents only; **not** search priors. Data: `benchmarks/pkmn_teams/{teams.json.gz,import_report.json,pools.json}`; code: `teamfinder/pkmnteams.py`, `scripts/import_pkmn_teams.py`.

## Champions folders found (10) and per-folder counts

| folder | team files | parsed | validated against | legal | not legal |
|---|---|---|---|---|---|
| `gen9championsbssregma` | 12 | 12 | the pool targets below | see pools |  |
| `gen9championsbssregmb` | 12 | 12 | the pool targets below | see pools |  |
| `gen9championsbssregmc` | 12 | 12 | the pool targets below | see pools |  |
| `gen9championsnationaldex` | 92 | 92 | gen9championsnationaldex | 7 | 85 |
| `gen9championsou` | 169 | 169 | gen9championsou | 145 | 24 |
| `gen9championsuu` | 71 | 71 | gen9championsuu | 54 | 17 |
| `gen9championsvgc2026regma` | 993 | 993 | the pool targets below | see pools |  |
| `gen9championsvgc2026regmb` | 786 | 786 | the pool targets below | see pools |  |
| `gen9championsvgc2026regmc` | 768 | 768 | the pool targets below | see pools |  |
| `gen9championsvgc2026regmd` | 240 | 240 | the pool targets below | see pools |  |

No BSS Reg M-D folder exists yet (the BSS pool is M-A to M-C). `championsou`, `championsuu` and `championsnationaldex` are Smogon ladder tiers (different rules: tier bans, not VGC/BSS bring-and-level rules). They are imported and validated against their own format but **not pooled**; most of their failures are tier bans, not import problems: nationaldex: <mon> has a move only available from an event. x44, <mon> is tagged ND Uber, which is banned. x37, <mon> is only obtainable from events - it needs to match one of its events: x36; ou: <mon> is tagged Uber, which is banned. x18, Raichu (Raichu-Mega-Y) is tagged Uber, which is banned. x4, <mon> is banned. x3; uu: <mon> is tagged UUBL, which is banned. x5, <mon> is banned by [Gen 9 Champions] OU. x4, Medicham (Medicham-Mega) is tagged UUBL, which is banned. x4.

## Cumulative pools (additive regulations), validated against the target regulation's rules with Showdown's validator

### doubles-mc (target `gen9championsvgc2026regmc`)

| source folder | legal | new (unique) | duplicate of an earlier regulation |
|---|---|---|---|
| `gen9championsvgc2026regma` | 993 | 992 | 1 |
| `gen9championsvgc2026regmb` | 786 | 781 | 5 |
| `gen9championsvgc2026regmc` | 768 | 768 | 0 |

Unique legal teams in the pool: **2541**. Failing validation: **0**.
Frozen held-out pool: seed 20261218, `random.Random(seed).sample(sorted unique valid ids, min(180, n))` -> **180** teams (of 2541); by source regulation (earliest folder the team appears in): {'regma': 71, 'regmb': 53, 'regmc': 56}.

### doubles-md (target `gen9championsvgc2026regmd`)

| source folder | legal | new (unique) | duplicate of an earlier regulation |
|---|---|---|---|
| `gen9championsvgc2026regma` | 993 | 992 | 1 |
| `gen9championsvgc2026regmb` | 786 | 781 | 5 |
| `gen9championsvgc2026regmc` | 768 | 768 | 0 |
| `gen9championsvgc2026regmd` | 240 | 238 | 2 |

Unique legal teams in the pool: **2779**. Failing validation: **0**.
Frozen held-out pool: seed 20261217, `random.Random(seed).sample(sorted unique valid ids, min(180, n))` -> **180** teams (of 2779); by source regulation (earliest folder the team appears in): {'regma': 80, 'regmb': 53, 'regmc': 37, 'regmd': 10}.

### singles-md (target `gen9championsbssregmd`)

| source folder | legal | new (unique) | duplicate of an earlier regulation |
|---|---|---|---|
| `gen9championsbssregma` | 11 | 11 | 0 |
| `gen9championsbssregmb` | 12 | 11 | 1 |
| `gen9championsbssregmc` | 12 | 12 | 0 |

Unique legal teams in the pool: **34**. Failing validation: **1**: `gen9championsbssregma/6ddbd7f7bceb`: Archaludon can't learn Mirror Coat..
Frozen held-out pool: seed 20261219, `random.Random(seed).sample(sorted unique valid ids, min(180, n))` -> **34** teams (of 34); by source regulation (earliest folder the team appears in): {'regma': 11, 'regmb': 11, 'regmc': 12}.

Findings: the regulations are additive in practice: every team legal under M-C is legal under M-D (the M-C pool's teams are a subset of the M-D pool, tested). The only team that fails any target is one BSS Reg M-A team (an Archaludon with Mirror Coat), reported above and left out of the pool, not dropped silently. A team that appears in several regulations' folders is kept once and tagged with the **earliest** folder (`source`), the others listed in `also_in` (duplicates: doubles 1 + 5 + 0 + 2 across A-D, singles 1). The singles M-D pool has only 34 unique teams, so its held-out pool is all of them.

Held-out pool definitions are committed before any game is played on them (this commit).
