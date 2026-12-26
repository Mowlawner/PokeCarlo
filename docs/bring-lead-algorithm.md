# Bring and lead selection (team preview) in the team finder

Code: `teamfinder/teamfinder/bot/greedy.py` (`GreedyPolicy._preview_choice`, inherited by `SearchPolicy`) and `teamfinder/teamfinder/bot/lead.py`.
Doubles Reg M-D: choose 4 of 6 to bring and 2 of those 4 to lead. This describes the default used by the search pilot
(`search-d1-allystay`: `lead_aware=True`, `preview_mode="best"`, `bring_weights="old"`, `lead_fragility=0`, `disguise_preview=0`). Optional
flags (`robust` preview, fitted bring weights, lead fragility, Disguise preview, bring punish) are listed at the end.
The weights are hand-set judgment constants, not fitted (except `BRING_WEIGHTS_FIT`, an off-by-default option).

## Inputs
- Our six `MonView`s: the real set (moves, ability, item, stat points), and the Mega form (`mega_calc`) when the item is a Mega stone.
- The foe's six species. With open team sheets (the default in the lab/benchmarks) their moves, items and abilities are known;
  otherwise `SetGuesser` samples sets from the usage prior.
- The damage calculator (`calc.py`, matches Showdown roll-for-roll) via `BattleView.dmg`.

## Step 1: pairwise matchups (6 x 6)
For our mon `i` and foe `j`:
- `off[i][j]` = best expected single-hit damage of any of i's damaging moves into j as a share of j's max HP, accuracy-weighted, capped at 1;
  spread moves are modelled with the spread reduction; a Mega-capable mon takes the better of base and Mega form; `+0.1` if i outspeeds j.
  Moves that only break an intact Disguise are skipped (see flaws).
- `dfn[i][j]` = the same for j's best move into i (min over our base/Mega forms, foe's Mega considered).
- `matchup[i][j] = off - 0.7 * dfn`.

## Step 2: score every bring of 4 (`subset_value`, 15 subsets), pick the argmax
Sum of six terms (code names in brackets):

| term | definition | weight |
|---|---|---|
| cover | mean over the 6 foes of the best `matchup` in the bring | 1.0 |
| avg | mean `matchup` over bring members and foes | 0.5 |
| mega | Mega values sorted desc, weights 1.0 / 0.35 / 0.15, each Mega valued `MEGA_BASE (0.25) + mean over foes of (off_mega + 0.1 speed - 0.7 dfn_mega)` | 0.5 |
| support | per member: sum of `SUPPORT_MOVES` (Follow Me/Rage Powder 0.2; Tailwind, Trick Room, Fake Out 0.15; Spore 0.12; Aura Veil 0.12; ...) + best `SUPPORT_ABILITIES` (Intimidate 0.15 ...); top two count fully, the rest half | 1.0 |
| synergy | 0.15 per weather abuser for each weather setter in the bring (sun/rain/sand/snow; Weather Ball counts as abusing all) | 1.0 |
| extra (`bring_extra`) | `0.6 * p_int * max(punish)` (a Competitive/Defiant/Guard Dog member against an Intimidate lead) + `0.5 * need` if any member blocks Fake Out/priority (Queenly Majesty, Armor Tail, Dazzling) + Beat Up/Justified combo 0.3 | 1.0 |

`p_int`, `p_fo`, `need` come from `foe_pressure`: each foe gets a lead propensity (1 + 0.6 Fake Out + 0.5 Intimidate + 0.4 speed control/redirect,
normalised, `min(0.9, 2x/total)`), and `p_int = P(their lead has an Intimidate user)` etc.; `need = min(1, 0.7 p_fo + 0.15 n_priority_users)`.
Per-member `punish` is 0.35 for Competitive with a special move or Defiant with a physical move (0.05 otherwise), 0.15 for Guard Dog/Contrary, +0.05 if Intimidate-immune.

The designated Mega is the brought Mega with the highest Mega value (used for the Mega's timing and the lead bonus).

## Step 3: pick the lead pair among the brought four (`lead_value`, 6 pairs), argmax
Chosen after, and conditioned on, the bring:
- `mean over foes of max(matchup[a][j], matchup[b][j])` (uniform over the six foes in the default mode)
- `+0.15` per Fake Out user, `+0.1` per Tailwind/Trick Room user in the pair
- `+0.15` if the designated Mega is in the pair
- `lead_extra`: `p_int * 1.0 * sum(punish - hurt)` (hurt 0.2 for a physical attacker with no Intimidate immunity or reaction); minus a Fake Out cost
  `p_fo * 0.8 * offavg(target)` on the pair's stronger attacker (0 if the pair has a blocker, x0.35 if the blocker is in the back, 0 for Ghosts);
  minus `p_redirect * 0.15 * (1 - spread share)` for single-target leads facing Follow Me/Rage Powder; `+0.6` Beat Up + Justified pair; `+0.3 * dfn_avg(partner)` for a redirector in the pair.

The team order is `[lead pair] + [the other two brought]`; the Mega, if any, is designated as above.

## Known flaws
1. **Best-member-per-foe lead scoring.** `max(matchup[a][j], matchup[b][j])` credits a pair for its better answer to every foe, so a
   fragile member is never penalised: the pair's weaker member can be KO'd on turn 1 without any cost in the score. The cover term for the bring
   has the same property. Example: Charizard Y (4x weak to Rock) leading into Mega Tyranitar. `lead_fragility` was a patch (off by default; not validated, see `results/2026-12-12-lead-fragility-validation.md`).
2. **Disguise.** Intact-Disguise targets were treated as untouchable (`dfn` 0 for our own Mimikyu), so Mimikyu looks free to lead. `disguise_preview` is the optional fix.
3. **Small additive bonuses swing picks.** `extra` (Competitive/Intimidate 0.6 x p_int x 0.35, Fake Out blocker 0.5 x need) is of the same size as the gap between
   the 3rd and 4th member's matchup terms, so it decides the fourth slot. In the no-prior team Empoleon wins the slot through this bonus (0.101), not matchup.
   Mamoswine (Snow only) is brought in 4 of 72 matchup-games.
4. **Coverage is a max.** A second-best answer to a foe adds nothing, and `cover` weighs a foe the team beats by 1% like one it loses to.
5. **Bring and lead are sequential.** The bring is optimised for coverage and extras, not for the lead's turn-1 exchange, and the lead is then picked inside it.
6. **No model of the opponent's choice in the default mode.** Foes are weighted uniformly; lead propensity only enters the pressure terms. `robust` mode weights foes by how likely they are to be brought.
7. **Static damage only.** No multi-turn plans (Trick Room turns, Follow Me + Helping Hand, setup), no switching, no items beyond damage, so support teams (Pest Control) are under-valued; weights are untuned.
8. **Species-level noise.** Terms are ~0.05 to 0.35, matchup differences between brings are often ~0.05, so small changes (a set tweak) flip the pick.

## Optional variants (all off by default)
- `preview_mode="robust"`: scores each bring against the foe's plausible brings (softmax temperature 0.15, half weight on the worst quarter).
- `bring_weights="fit"`: `BRING_WEIGHTS_FIT = cover 0.56, avg 1.0, mega 0.35, support 0.10, synergy 1.0, extra 1.0` (fit on 24 teams x 12 lab opponents, `results/2026-12-11-lead-scorer.md`; leave-one-team-out gain +2.7, inside noise).
- `lead_fragility`, `bring_punish`, `disguise_preview`: see `results/2026-12-11-mega-tyranitar-sand.md` and `results/2026-12-12-lead-fragility-validation.md`.

## Earlier evidence
`results/2026-12-10-lead-regret.md`, `2026-12-11-lead-scorer.md`: regret of the scorer's pick vs the best of the 90 options (+9 to +17 points on two teams, noisy).
