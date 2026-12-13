# Pre-registration: are flagged ("rarely mattered") items replaceable? (written 2026-12-12 before any ablation game)

- **Cases (frozen):** the 16 flagged (team, member, item) slots of `results/2026-12-12-item-matter.md` (under 10% mattered, at least 30 games brought), with the
  alternative item fixed by a rule, not by results, in `item_ablation_cases.json` (same commit as this file). Rule (`scripts/experiments/item_ablation2.py resolve`): the member's
  most-used item in the usage prior that is not its current item, not on the team (item clause), not a Mega stone and not dead on that set (`deadweight`); if the species has no
  usage data, the first of Sitrus Berry / Leftovers that is free. One swap per case; the other five members are unchanged.
- **Test:** the base team vs the team with the swapped item, pilot `search-d1-allystay` vs the greedy bot, open sheets, the same 12 opponents as the diagnostic (Battle Lab for doubles,
  the first 12 real teams of the singles pool for singles), 100 games per opponent per arm (1,200 games per arm; 8 base arms + 16 swapped arms = 28,800 games), nice 19, 2 workers.
  Games are paired by opponent (not by dice: the CRN seed includes the team's items, so the two arms do not share dice; the per-opponent differences carry the game noise).
  The opponents are the ones the flags were measured on (no fresh pool), so the flag itself is not re-tested here.
- **Per case:** per-opponent difference (swapped minus base) over the 12 opponents, 95% t interval (11 df). Verdict: "item matters" if the whole interval is below 0;
  "alt better" if it is above 0; otherwise "replaceable (alt not worse)". With 12 opponents x 100 games the interval half-width is about 3-5 points, so a single case can only
  rule out large losses.
- **Overall (the claim "rarely matters means replaceable"):** pooled mean of the 16 case differences with a 95% t interval over cases (15 df). The ablations **back up** the flags only if the
  pooled interval's lower bound is above -1.0 point **and** at most 2 of the 16 cases are "item matters". Otherwise they do not, and step 4 is not built.
  Reported with the selection caveat that the flags came from the same teams and opponents. Defaults unchanged either way.
