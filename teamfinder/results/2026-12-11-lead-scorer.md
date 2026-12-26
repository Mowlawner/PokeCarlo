# Lead scorer vs lead regret (2026-12-11)

Starting point: lead regret +9.4 points (Anti25) and +17.5 (Top 7 Glimmora) against the best bring+lead found by playing the options out.

## What the regret data showed

- Glimmora was brought in 3 of 12 matchups where the best options bring it in 11 (and keep it in the back); the scorer under-valued its support and Toxic Spikes-like utility.
- Raichu x Salamence was the worst cell for both teams.
- A preview bug: poke-env lists regional formes twice at preview (a "ghost" seventh slot). The duplicate Samurott-Hisui slot could be chosen as a lead. Fixed by slicing the preview to the team size.
- Fitting the scorer's term weights on a staged bring dataset (`bot/greedy.py` `BRING_WEIGHTS_FIT`) gained +2.7 points in leave-one-team-out.

## Changes

- Ghost-slot fix; Beat Up combo and Justified terms in `bot/lead.py` (for the Beat Up teams); timed Mega as a branch (see `2026-12-11-mega-timing.md`).
- `search-d1-bw` (fitted bring weights) is an option, not the default.

## Re-measured regret (same cells)

| team | before | after |
| --- | --- | --- |
| Top 7 Glimmora | +17.5 | +13.2 |
| Anti25 | +9.4 | +12.4 |

Neither change is significant: the sample is 12 matchups per team, so a single cell moves the mean by several points. The Blastoise x Salamence cell was measured separately
and now picks the better lead. Conclusion: the scorer's remaining misses are cell-specific; the fitted weights are kept as an option (`bring_weights = "fit"`) and not the default because
the leave-one-team-out gain is inside noise.
