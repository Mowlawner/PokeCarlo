# Pre-registration: lab-like bring in singles (bring 3 of 6), written 2026-12-14 before any study game

Follow-up to `bring_robust_validation.md` (doubles, where a 50/50 blend of our bring and the fitted lab-like bring became the
search default). Question: does that model carry over to singles, and how do the singles finalists score once the bring is
not our argmax?

## Teams, pool, pilots
- The 10 singles finalists `Search Singles/Island 1 Top 1-5` and `Island 2 Top 1-5` (originals; Takeout = `Island 2 Top 4 (g6-42)`).
  All 10 pass the Showdown validator under M-D rules (`gen9championsbssregmd`, checked before writing this).
  The 7 `Search Clean Singles` copies are not part of this study.
- Pool: the frozen singles M-D pool (`pkmnteams.held_out("singles-md")`, 34 teams), 50 games per opponent, CRN 1.
- Our pilot `search-d1-allystay`; opponents also `search-d1-allystay` (the strong-opponent setting of the doubles validation).
  (The earlier Takeout figure of 75.4% used greedy opponents, so it is not directly comparable.)
- Arms (same games via CRN, 1,700 games per team per arm, 51,000 games in total):
  - `own`: our scorer's bring of 3 and lead.
  - `random`: uniform random bring of 3 and lead (`+lab100b0`).
  - `beta3`: the doubles-fitted β = (3, 3) applied to our singles scorer's values (`+lab100b3`). Sensitivity only.
- Pipeline check before writing this: 48 games on Fixtures/Sand (not a study team), 36 games/s, so about 25 minutes for the run.

## Rule 1: does the doubles bring model transfer? (decided now)
β was fitted on the per-member brought/led counts of two real doubles lab reports. Using it in singles needs real singles
bring or lead data: per-member brought or led counts from real singles Battle Lab runs, or win rates of our teams in a
real singles lab. **We have none.** `battle_lab_results.json` holds five doubles runs only.
The scale of the scorer's values also differs between formats: subsets of 3 vs 4, and a single-mon lead value vs a pair value.
So the same β does not mean the same amount of randomness.
**Decision: the transfer is not justified, so singles fall back to a uniform random bring (β = 0).** The primary
singles score is the blend w = 0.5: 0.5 × own + 0.5 × random. `beta3` is reported only as a sensitivity arm, together with
the bring/lead rates it produces. Its results cannot overturn this rule.

## Rule 2: no singles default changes in this study
Any change to a singles default (playing a lab-like bring in singles searches, β, the dead-member penalty) would require the
blend to predict real singles outcomes better than our own bring. The requirement is the analogue of the doubles rule:
MAE vs real at least 3 points lower and better for most teams. With no real singles outcomes, that check cannot run, so
it cannot pass. **Singles defaults stay unchanged.** In singles, `+lab<pct>` without an explicit β remains a no-op, so
singles searches keep playing our own bring. The dead-member flag (our scorer brings a member in under 10% of games) is
already format-agnostic and stays a flag. Real data that would allow the check: at least four of our singles teams with a
full real singles lab run, or per-member bring counts from real singles reports.

## Reported (descriptive; no significance claims across teams)
- Per team: own, random and beta3 win rates with Wilson 95% CIs over games. The blend, and blend − own with an
  opponent-clustered paired 95% CI (34 opponents).
- Per member: our scorer's bring and lead rates (own arm). Dead members: brought in under 10% by our scorer. Also the
  actual bring/lead rates under beta3, and a uniformity check on the random arm (about 50% brought, 1/6 led).
- Ranking of the 10 finalists by own vs by blend: Spearman, and whether the top team changes. Takeout's rank under both.
- "Bring-fragile": a team whose random − own drop has an opponent-clustered CI excluding 0 and is at least 10 points.
