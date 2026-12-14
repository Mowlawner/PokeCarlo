# Island 4 lab study, mechanics fixes, and bring-robust scoring (2026-12-14)

Protocols, written before the games they cover:
- `benchmarks/preregistered/lab_island4_protocol.md`
- `benchmarks/preregistered/bring_robust_validation.md`

Data: `results/data/2026-12-14/`. Settings throughout: `search-d1-allystay` on both sides, CRN 1, 2 concurrent battles,
nice 19.

## 1. Island 4 (Mega Salamence / Snorlax / Sylveon) in the real lab

Real result: 535-657-8 (44.6%). Our search scored it ~79%. Island 4 numbers are on the old code, the same as the 1b study.

| | win % |
| --- | --- |
| lab copy (12 × 60) | 60.8 [57.2, 64.3] |
| pkmn M-C pool (180 × 4) | 64.4 [60.9, 67.9] |
| real lab | 44.6 |

- **Per matchup:** MAE 28.5, bias +16.2, Spearman −0.12. The copy is far too high against Archaludon Rain (+47),
  Blastoise Salamence (+47), Staraptor Raichu (+45), Volcarona Glimmora (+39) and Charizard Tailwind (+36). It is too
  low against Sun TR (−31), Snow (−21) and Gengar Perish (−16).
- **Our bot's bring** (free arm, 720 games): Salamence 100%, Sneasler 99%, Tyranitar 71%, Sylveon 50%, Snorlax 40%,
  Volcarona 22%. Leads are almost always Salamence and Sneasler (91%). **The lab never brought Sylveon**, while our bot
  brings it in half its games: 49–58 of 60 against Charizard Tailwind, Sand, Blastoise Salamence and Tailroom. This is
  the mirror image of 1b. There our bot never brought two members the lab used; here it relies on a member the lab
  never uses.
- **Random bring:** 48.1% against 60.8% free, a drop of +12.8 [+1.0, +24.6], which is 79% of the +16.2 gap. Under the
  pre-registered rule this reads "**partly**": the drop's CI excludes 0, but its lower bound (+1.0) is under half the
  gap. Random bring also tracks the real per-matchup numbers better: MAE 16.5 vs 28.5, Spearman +0.38 vs −0.12.
- **Per member in the random arm:** the team is +16 points with Salamence brought (53.1 vs 36.7), so our bot is right to
  always bring it. Sylveon is +7 when brought (50.1 vs 43.4), so the lab skipping Sylveon is consistent with the lab
  scoring this team lower.

## 2. Mechanics fixes

Code: `calc.py`, `bot/state.py`, `bot/greedy.py`, `bot/search.py`, `battle.py`. Tests: `tests/test_mechanics_twoturn.py`
(13). Full suite: 362 passed.

- **Rage Fist:** base power 50 + 50 per hit taken, max 350. The hit count comes from battle messages (one per damaging
  hit of another Pokémon's move). It resets when the Pokémon leaves the field: the Champions mod does that in
  `clearVolatile`, unlike SV. Rage Fist is no longer in `UNMODELED_MOVES`, and the calc-check scenario that used to
  skip it now matches.
- **Glaive Rush:** the user takes double damage, and moves into it always hit, until it next moves. Our use is priced:
  the attacks from foes moving after it this turn, plus half of next turn's incoming. A foe under Glaive Rush draws fire.
- **Two-turn semi-invulnerable moves** (Phantom Force, Fly/Bounce, Dig, Dive):
  - While a foe is charging, only the listed exceptions connect.
  - Its threat is its prepared move at its chosen target, and it can't Protect.
  - Our own charge turn discounts the damage ×0.75 and values the dodge.
  - The search hides the charging user for the rest of the simulated turn.
- **Contrary:** a self-lowering attack is a gain: 0.12 per stage, half past +2, nothing at +6. The search applies a
  Contrary user's stat changes. Non-Contrary self-drops keep the old flat cost: simulating every drop would charge
  about 0.3 for Leaf Storm's −2 and would be a separate change to the bot.

**Effect on the lab gap: none.** With our own bring, the new code moves the lab copy by under 2 points for five teams,
with every CI including 0. The exception is Search/Top 1 at +5.1 [+0.2, +10.1], which moves it further from the real
lab. Overall MAE vs real goes 16.8 → 17.5 (lab copy) and 15.9 → 16.2 (pkmn M-C). The fixes are kept as correctness
fixes, but they don't explain why the lab scores these teams lower. The 1b diagnosis pointed the same way: those
mechanics were played differently, but the bring was the larger factor.

calc-check: 1977 of 1978 match. The one mismatch (Whimsicott's Moonblast into Mega Meowstic in sand) was already there
before these changes and is listed under known issues in the README.

## 3. Lab-like bring model

`bot/labbring.py` draws the bring from P(S) ∝ exp(β_b · subset_value) and the lead from P(lead | S) ∝ exp(β_l ·
lead_value), using our preview scorer's own values. It was fitted on the two reports with per-member brought/led counts
(Anti25 Top 2 Repaired and Top 7 Glimmora, 24 matchups) by maximum likelihood.

Leave one team out:

| held out | β (fitted on the other) | log-lik: model / uniform / our argmax | brought/led MAE (points): model / uniform / argmax |
| --- | --- | --- | --- |
| Anti25 | (5, 2) | −8494 / −9166 / −17415 | 23.1 / 27.0 / 30.6 |
| Glimmora | (2, 5) | −8325 / −9166 / −19073 | 23.1 / 26.5 / 33.5 |

The model beats uniform for both held-out teams, so the protocol's random fallback isn't used. The final fit on both
teams is β = (3, 3).

The model is only a partial description of the lab:
- It does not reproduce the lab never bringing Island 4's Sylveon: it predicts 61%, against 58% for our argmax and 0%
  in the lab.
- It predicts 1b's Serperior leading in 26% of games, against 0% for our bot and about 50% in the lab.
- The lab plays 2–3 fixed lineups per matchup; the model samples a fresh one each game.

## 4. Six-team validation (pre-registered)

Win % per team; real lab values from `benchmarks/battle_lab_results.json`.

| team | real | current (old code, own bring) | mechanics only | **blend w = 0.5** | blend − 3/dead member | w = 1 |
| --- | --- | --- | --- | --- | --- | --- |
| **lab copy (12 × 60)** | | | | | | |
| Dec 11 Top 1 | 66.9 | 63.3 | 65.0 | 59.7 | 56.7 | 54.3 |
| Search/Top 1 | 30.9 | 48.9 | 54.0 | 47.8 | 41.8 | 41.5 |
| Anti25 Top 2 Repaired* | 45.3 | 69.3 | 68.2 | 56.2 | 53.2 | 44.3 |
| Top 7 Glimmora* | 61.0 | 67.6 | 67.4 | 61.3 | 61.3 | 55.3 |
| 1b | 44.3 | 76.9 | 78.5 | 68.3 | 62.3 | 58.2 |
| Island 4 | 44.6 | 60.8 | 61.1 | 57.7 | 57.7 | 54.3 |
| **pkmn M-C (180 × 4)** | | | | | | |
| Dec 11 Top 1 | 66.9 | 62.2 | 63.9 | 59.7 | 56.7 | 55.6 |
| Search/Top 1 | 30.9 | 56.0 | 56.4 | 48.5 | 42.5 | 40.7 |
| Anti25 Top 2 Repaired* | 45.3 | 59.6 | 59.6 | 51.1 | 48.1 | 42.6 |
| Top 7 Glimmora* | 61.0 | 65.4 | 64.6 | 60.8 | 60.8 | 56.9 |
| 1b | 44.3 | 71.7 | 75.3 | 65.8 | 62.8 | 56.4 |
| Island 4 | 44.6 | 64.4 | 64.2 | 57.3 | 57.3 | 50.4 |

\* The bring model's training teams.

Members our bot brings in under 10% (own arm):
- Dec 11: Mamoswine
- Search/Top 1: Audino and Zoroark-Hisui
- Anti25: Kommo-o
- 1b: Slowbro-Galar and Serperior (lab copy); Slowbro-Galar only on pkmn M-C

| score | lab copy: MAE / bias / Spearman | 4 out-of-sample teams: MAE / Spearman | teams with smaller error than current | pkmn M-C: MAE / bias / Spearman |
| --- | --- | --- | --- | --- |
| current | 16.8 / +15.7 / +0.20 | 17.6 / +0.40 | – | 15.9 / +14.4 / +0.14 |
| mechanics only | 17.5 / +16.9 / +0.20 | 18.9 / +0.40 | 3/6 | 16.2 / +15.1 / +0.14 |
| **blend w = 0.5 (primary)** | **12.1 / +9.7 / +0.31** | **15.3 / +0.40** | **5/6** | **10.8 / +8.4 / +0.31** |
| blend − 3 per dead member | 10.1 / +6.7 / +0.14 | 13.1 / +0.20 | 5/6 | 9.3 / +5.9 / +0.14 |
| w = 1 (sensitivity) | 8.9 / +2.5 / +0.23 | 11.7 / +0.32 | 5/6 | 7.6 / +1.6 / +0.49 |

Per-matchup MAE on the lab copy, over the 65 cells with real values: current 26.8, mechanics only 27.0, blend 20.7,
w = 1 17.1.

**Decision rule:**
1. Lab MAE at least 3 points lower and 5 of 6 teams better: yes (16.8 → 12.1, 5/6).
2. pkmn M-C MAE no worse: yes (15.9 → 10.8).
3. Out-of-sample lab MAE lower: yes (17.6 → 15.3).

**The search default changes:** `SearchConfig.lab_bring_share = 0.5` (CLI `--lab-bring-share`, default 0.5). Our side
plays the lab-like preview in half its games; opponents are unchanged. The dead-member penalty was a secondary score,
so it stays off (`--dead-member-penalty 0`). Dead members are now listed for every finalist.

**Caveats:**
- Six teams is a small sample. The blend mainly removes part of a uniform optimism (bias +15.7 → +9.7); the ranking
  barely improves (Spearman +0.20 → +0.31 on the lab copy).
- The biggest overrating, 1b (+24 under the blend), is still not fixed.
- Two of the six teams trained the bring model. On the other four the gain is smaller (17.6 → 15.3).
- w = 1 and the penalty variant score better on MAE. They were pre-registered as sensitivity and secondary, so they
  are not adopted on this evidence; choosing them now would be selection on the same six teams. A future check with
  new real-lab teams could compare w = 0.5 against w = 1.
- Searches started before this change resume only with `--lab-bring-share 0`, because the checkpoint key includes the
  config.
