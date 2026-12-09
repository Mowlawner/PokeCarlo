# Search: Normal-type, top 10 species excluded, 2+ Megas (Reg M-D, M-C stats)

Run `20261209-014727-optionA-normal`, config `configs/normal_no_top10.toml`
(`allowed_types = ["Normal"]` on the base forme, `exclude_top_n = 10`, `min_megas = 2`,
`prior_free_rate = 0.2`). Greedy bot (commit on `feature/search-ablation`) on both sides.

- Search: 30 generations; population 24, 48 offspring, 8 immigrants; successive halving
  80 → 40 → 24 with **32 fresh opponents per round**, 1 game each; 138,240 games.
- Reporting: **held-out pool only** (150 usage-sampled opponents, seed 9001, never seen by
  the search), 4 games per opponent (n = 600 per team).
- Wall time 34.6 min (estimate 34.0); 0 failed battle jobs.

## Held-out win rates (95% Wilson CI)

| team | held-out | 95% CI | Megas |
| --- | --- | --- | --- |
| **Normal 1**: Staraptor-M, Snorlax, Pyroar-M, Kangaskhan, Farigiraf, Maushold | **59.5%** | 55.5–63.4 | 2 |
| **Normal 2**: Pyroar-M, Staraptor-M, Farigiraf, Snorlax, Zoroark-H, Maushold | **59.3%** | 55.4–63.2 | 2 |
| **Normal 3**: Snorlax, Staraptor-M, Maushold, Pyroar-M, Farigiraf, Audino-M | **57.5%** | 53.5–61.4 | 3 |
| other finalists (7) | 51.7–57.0% | | 2 |
| Sand (baseline) | 56.3% | 52.3–60.2 | 2 |
| Pest Control (baseline) | 45.0% | 41.1–49.0 | 3 |

- **Pest Control is beaten clearly**: every top-3 CI lies above Pest Control's.
- **Sand is matched, not beaten**: the top teams are 1–3 points higher but the CIs overlap.
  Neither fixture can be *found* in this mode (neither is all Normal-type).
- The three were picked as the best 3 of 10 finalists on this same held-out pool, so their
  rates are mildly optimistic (best-of-10 selection). The search's own #1 by score was the
  *lowest* finalist on held-out (51.7%): selection on the search's noisy scores has a real
  winner's curse, which is why only held-out numbers are reported.

## Ablation (held-out; member vs best alternative, paired 95% CI)

delta = team − team with that member swapped for the best alternative found on a separate
selection stream (positive = pulling weight).

| team | member | delta | 95% CI | best swap | verdict |
| --- | --- | --- | --- | --- | --- |
| Normal 1 | Maushold | +6.7 | +1.1, +12.3 | Arboliva | pulling weight |
| | Kangaskhan | +6.0 | −0.6, +12.6 | Heliolisk | likely useful |
| | Staraptor-M | +5.2 | −1.9, +12.2 | Drampa | likely useful |
| | Pyroar-M | +5.0 | −2.1, +12.1 | Drampa | likely useful |
| | Snorlax | +3.3 | −2.1, +8.8 | Zoroark-H | swappable |
| | Farigiraf | +1.7 | −3.3, +6.7 | Zoroark-H | swappable |
| Normal 2 | Farigiraf | +11.0 | +5.0, +17.0 | Drampa | pulling weight |
| | Pyroar-M | +8.3 | +1.8, +14.8 | Pidgeot | pulling weight |
| | Snorlax | +5.2 | +0.0, +10.3 | Oranguru | pulling weight (borderline) |
| | Staraptor-M | +3.5 | −3.6, +10.6 | Kangaskhan | swappable |
| | Zoroark-H | +3.0 | −2.0, +8.0 | Oranguru | swappable |
| | Maushold | +0.5 | −5.5, +6.5 | Kangaskhan | swappable |
| Normal 3 | Pyroar-M | +6.2 | −1.4, +13.8 | Kangaskhan | likely useful |
| | Farigiraf | +3.5 | −3.4, +10.4 | Kangaskhan | swappable |
| | Maushold | +1.7 | −5.3, +8.6 | Kangaskhan | swappable |
| | Snorlax | +1.0 | −4.6, +6.6 | Zoroark-H | swappable |
| | Audino-M | +0.3 | −6.0, +6.7 | Kangaskhan | swappable |
| | Staraptor-M | −0.5 | −7.5, +6.5 | non-Mega Staraptor | swappable |

No member is clearly *worse* than its best alternative. In Normal 3, the third Mega
(Audino) adds nothing measurable, and Kangaskhan is the most common best swap.

## Exploit check: held-out win rate vs opponent-bot variants (60 opponents × 2)

| opponent bot | Normal 1 | Normal 2 | Normal 3 | Sand | Pest Control |
| --- | --- | --- | --- | --- | --- |
| greedy (default) | 67.5% | 60.8% | 61.3% | 63.7% | 42.9% |
| greedy-argmax (no randomness) | 65.8% | 63.3% | 51.7% | 62.5% | 42.5% |
| greedy-switchy (switches freely) | 68.3% | 63.3% | 55.0% | 71.7% | 42.5% |
| greedy-protective (Protects more) | 70.0% | 55.8% | 54.2% | 66.7% | 46.7% |
| greedy-noprotect (Protects rarely) | 66.7% | 58.3% | 55.8% | 63.3% | 44.2% |

n = 120 per cell (±~9 points). **No finalist depends on a particular bot habit**: Normal 1
is flat (66–70%); Normal 2 stays within 56–63%. Normal 3 has the widest spread (52–61%,
lowest vs the deterministic bot), borderline at this sample size but worth re-testing if it
is used.

## Battle logs (12 games per team, default bot)

They win mostly through sound play:
- **Mega Staraptor's Contrary** is the engine. Close Combat raises its defences, and an
  opposing Intimidate becomes +1 Attack. Normal 1 vs Maushold/Gengar: "Kangaskhan: Fake Out
  -> Gengar … Staraptor: Close Combat -> Maushold … FAINTED … OPP sends Incineroar … US
  Staraptor atk +1", then "Close Combat -> Incineroar … FAINTED".
- **Fake Out + spread damage**: Normal 1 vs Venusaur/Garchomp: turn 1 Kangaskhan Fake Outs
  Mega Garchomp while Pyroar protects; turn 2 "Pyroar: Heat Wave … Venusaur FAINTED …
  Garchomp is brn", "Kangaskhan: Double-Edge -> Garchomp … FAINTED".
- **Redirection used well**: same game, turn 4 "Maushold: Follow Me" absorbs Kingambit's
  Kowtow Cleave while "Kangaskhan: Sucker Punch -> Rotom … FAINTED".
- **Helping Hand for KOs**: Normal 3, turn 3 "Farigiraf: Helping Hand -> Staraptor",
  "Staraptor: Close Combat -> Politoed … FAINTED".

Bot quirks seen, on both sides, none deciding the logged games:
- Opponents Protect at very low HP to stall a lost position (Normal 2: Mega Volcarona at
  13% protects on turns 6, 7 and 9). Counted across logs this is as common in Sand's games
  (10) as in the finalists' (1–10), so it doesn't explain the finalists' edge.
- The opposing bot switches Intimidate users into Contrary Mega Staraptor (in 3–5 of 12
  games per finalist). A human would avoid this, but the finalists won 58% of those games
  vs 67% overall, so they don't depend on it.
- Our own bot's blind spots: Population Bomb into Rocky Helmet (Maushold KO'd itself on its
  own 10 hits; the calc doesn't model contact recoil), Overheat spammed while SpA falls,
  and occasional failed second Protects.

## Common pattern

- **Same core in all three**: Mega Staraptor (Jolly, Close Combat/Brave Bird, Contrary) +
  Mega Pyroar (Timid, Heat Wave/Overheat) + Farigiraf (Armor Tail, blocks enemy priority) +
  Maushold (Technician Population Bomb, Follow Me) + Snorlax; the sixth slot varies
  (Kangaskhan, Scarf Zoroark-Hisui, Mega Audino).
- **Two Megas is the sweet spot**: the triple-Mega variant ranks third and its third Mega
  ablates to zero.
- **Speed control is raw speed + Fake Out + priority blocking**, not Tailwind or Trick
  Room: Trick Room is on every Farigiraf but was used 0–4 times in 12 games; Fake Out
  (Kangaskhan) every game for Normal 1.
- The search converged: the population went from 17 to 8 distinct species. A run with a
  higher prior-free rate or more immigrants would explore more.
