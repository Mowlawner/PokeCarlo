# Pre-registration: Takeout forced brings, written 2026-12-15 before any study game

Question: our singles scorer brings Takeout (`Search Singles/Island 2 Top 4 (g6-42)`) as Charizard 100%, Mimikyu 89%,
Sneasler 61%, Metagross 51%, and never Primarina or Quaquaval (`results/2026-12-14-singles-bring.md`). The Dec 11 note and
Eli's playbook default to Scarf Quaquaval lead + Charizard + Mimikyu/Primarina. Which bring plays better in our sim, and
why does the scorer rate Quaquaval and Primarina low?

## Design
- Pool: singles M-D pool (34 teams, `pkmnteams.held_out("singles-md")`), `singles-md` format.
- 50 games per opponent per arm, CRN 1: the same seeds for every arm, so arms are paired by seed. 1,700 games per arm,
  6,800 in total.
- Opponents: `search-d1-allystay`. After team preview, all four arms play as `search-d1-allystay` (ForcedSearch with the
  same settings); only the preview differs. The designated Mega is the best one among the brought; Charizard-Y in
  (b)-(d).
- Arms (bring of 3; the first listed member leads):
  - (a) **own**: our scorer's bring and lead, the reference arm.
  - (b) **Quaquaval lead + Charizard + Mimikyu**: the playbook default.
  - (c) **Quaquaval lead + Charizard + Primarina**: the playbook alternative. The user listed Quaquaval first, and the
    playbook leads with Scarf Quaquaval.
  - (d) **Charizard + Mimikyu + Sneasler**: our scorer's most common trio. No lead was given, so the bring is forced and
    the **lead is our scorer's own pick** among the three.
- Run settings: nice 19, 2 concurrent battles. No defaults change, whatever the outcome.

## Reported
- Each arm's win rate with a Wilson 95% CI over games.
- (b), (c), (d) each minus (a), and (b) minus (d): the mean over opponents with an opponent-clustered paired 95% CI
  (t, df = 33). Four contrasts, so a CI that only just excludes 0 is weak evidence; stated as such.
- "Better than our pick" means the contrast's CI is entirely above 0, and "worse" entirely below. Otherwise there is no
  detectable difference.
- Per opponent: the opponents where the arms differ most. For each contrast, the 5 largest |difference|, with per-cell
  rates (50 games each, so a cell's CI is about ±14 points).
- The bot's actual bring and lead counts for arm (a). A check that the forced arms played exactly the forced lineups.

## Scorer diagnostics (no win rates)
The scorer is deterministic given the opponent's sheet, so arm (a)'s preview against each of the 34 opponents is recorded.
For each preview:
- Per member: mean matchup over the six foes (off − 0.7 × dfn), mean off, mean dfn, Mega value, support value, and
  lead value.
- The subset value of brings (a)-(d), with the parts (cover / avg / mega / support / synergy / extra), and their rank
  among the 20 possible brings.

The note shows the per-member table for a few previews (the three opponents where (b) − (a) is largest and the three where
it is smallest), plus pool-wide means. It explains which terms keep Quaquaval and Primarina out.
