# Mega now or later (`search-d1-mt`, 2026-12-11)

**What changed.** The bot used to give the designated Mega a flat +0.45 for evolving, so it evolved on the first chance (the other
Megas held a -1.0 penalty). `mega_timing="timed"` replaces that bonus with what waiting actually risks:
`bonus = 0.10 (tempo) + 4 turns x per-turn advantage of the Mega form x P(the holder is KO'd this turn) + flinch term`.
The per-turn advantage is computed from the real form on the current board (damage dealt up, damage taken down, speed passed),
the flinch term is +/-0.4 x P(Fake Out aimed at it) when only one form's ability blocks the flinch (Inner Focus Dragonite waits;
Multiscale after Mega does not block it). The turn's own gain or loss from the form is already priced by the option's damage and,
in the search, by the simulation (which swaps in the Mega's types, ability and stats before the moves resolve). Evolving now
and waiting are both real branches of the search, so the choice is the one with the better simulated turn, not a fixed rule.
Nothing delays forever: the tempo term and the simulated gain of the form pull toward evolving, and the loss-risk term grows
when the holder is under threat.

**Delays** (3 teams x 12 Battle Lab opponents x 6 games = 216 battles with a chance, `search-d1-mt`; the old policy delays 0 of 216):
17 of 216 battles (7.9%) waited on the first chance (Venusaur 10, Dragonite 7); 1 battle never evolved. Example turns (turn 1):
- Dragonite (Inner Focus -> Multiscale) vs a Fake Out lead: advantage +0.17, flinch swing -0.175, bonus -0.075: waits, uses
  Extreme Speed/Protect behind its Inner Focus, and evolves next turn.
- Venusaur vs leads where its Mega adds little this turn (advantage +0.10, P(KO) 0): bonus +0.10 and the other branch simulates
  better, so it attacks as the base form first.
All 17 delays are in `data/runs/mega-report.json` (battle, turn, advantage, loss risk, flinch term, bonus).

**Win rate** (pilot against `search-d1-labopp`, Battle Lab, 12 opponents x 200 games per team, common random numbers; pilots
`search-d1-allystay` vs `search-d1-mt`, both with the ally-stay pricing):

| team | allystay (always) | mt (timed) | diff |
| --- | --- | --- | --- |
| Top 7 Glimmora | 72.2% | 73.4% | +1.2 |
| Search MD Screen Top 1 | 65.3% | 66.4% | +1.1 |
| Anti25 Top 2 fixed | 60.8% | 63.1% | +2.3 |
| Mono Grass 3 Top 1 | 21.8% | 21.0% | -0.8 |
| Mono Grass 1 Top 1 | 11.4% | 11.2% | -0.2 |

Mean difference +0.7 points; each team's 95% half-width is about 2.7 points (n = 2,400 games per cell), so this is **no worse within noise**,
with a hint of gain on the Dragonite teams (the Anti25 team's +2.3 is the only one near significance) and nothing lost on the Grass teams.
Per the standing rule, timed Mega is the default (`GreedyPolicy(mega_timing="timed")`); `mega_timing="always"` restores the old flat bonus.

**Correction (2026-12-26):** the sentence above misdescribes the code. `GreedyPolicy`'s class default is still
`mega_timing="always"`. Timed Mega is on only through the `greedy-mt` policy (`ally_cost`, `ally_stay`,
`mega_timing="timed"`), which became the search's default pilot (`SearchConfig.policy`, `search --policy`). Plain
`greedy` and the `search-d1*` pilots keep the flat Mega bonus unless they say otherwise (`search-d1-mt`).
