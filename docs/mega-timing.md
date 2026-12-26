# When the bot Mega Evolves (singles and doubles)

Code: `teamfinder/teamfinder/bot/greedy.py` (`_preview_choice`, `_options`, `_mega_bonus`, `_mega_advantage`, `_flinch_swing`,
`_joint_value`) and `teamfinder/teamfinder/bot/search.py` (`_root`, `_search`, `_step`). Existing tests: `teamfinder/tests/test_mega_timing.py`.
Past results: `teamfinder/results/2026-12-11-mega-timing.md`.

## Summary
There is no hard rule "Mega on turn 1". Every move option has a Mega variant and a plain variant, and the Mega variant is
priced with the Mega form's numbers plus a **Mega bonus**. With the default policy the bonus is a flat constant big enough that the
designated Mega evolves on its first chance almost always; only the opt-in `mega_timing="timed"` makes it depend on the board.
Which Mega policy runs depends on the policy name:

| policy | Mega rule |
|---|---|
| `greedy`, `search-d1`, `search-d1-allystay` (the pilot in all the recent A/Bs, "off") | `mega_timing="always"`: flat bonus |
| `greedy-mt`, `search-d1-mt` (`greedy-mt` is the `SearchConfig` default pilot) | `mega_timing="timed"` |

## 1. Which Pokemon is the Mega (team preview, singles and doubles)
At team preview `_preview_choice` (both formats) computes, for each of our Megas, `mega_value = MEGA_BASE (0.25) + mean over the foe's six
of (offence of the Mega form + 0.1 if it outspeeds - 0.7 x damage taken by the Mega form)`, and designates the highest-valued Mega among
the brought four (`PreviewInfo.designated`; `lead_value` adds 0.15 for a lead pair holding it). Exactly one Mega is used per battle:
- `_joint_value` returns -inf for a turn where both slots Mega Evolve;
- every other Mega-holder gets `-HOLD_PENALTY = -1.0` on its Mega options while the designated one is alive, so it holds its stone;
- if the designated Mega has fainted, the best remaining Mega (by `mega_value`) takes over;
- after one Mega Evolves, Showdown (and the search simulation) allow no second one on that side.
The one-Mega rule is a game rule. Megas are never capped at team building.

## 2. The per-turn decision
`_options` lists, for each move and target, a plain option and (if `battle.can_mega_evolve` and the mon has a Mega form) a `mega=True`
option, in both singles and doubles. `_move_option` scores the Mega variant **with the Mega form** (`atk_mega`: its attack and typing for
damage dealt, its defences and typing for the danger term, its speed for who moves first, its ability for the status/priority checks),
and adds `_mega_bonus`:

- no preview info: `MEGA_BASE = 0.25`;
- designated Mega, `"always"`: `MEGA_BASE + 0.2 = 0.45`;
- designated Mega, `"timed"`: `bonus = MEGA_TEMPO (0.10) + MEGA_HORIZON (4) x max(MEGA_ADV_FLOOR 0.03, advantage) x P(holder KO'd this turn) +
  flinch swing`. `advantage` is the Mega form's per-turn gain on this board against the foes on the field (damage dealt up, damage taken
  down, +0.1 for passing a foe's speed). `flinch swing` is +/-0.4 x P(Fake Out aimed at it) when only one form's ability blocks the
  flinch (Inner Focus / Shield Dust / Covert Cloak: base Dragonite waits, Multiscale does not block it);
- another Mega-holder: -1.0 (see above).

Doubles joint choice: the two slots' options are combined (`_joint_value`: option values + damage interactions), the top 5 joint actions
(plus the best line that switches each slot) go into the one-turn search (`SearchPolicy._search`): each is simulated by `_step` against the
foe's 5 most likely replies (softmax-weighted by the scorer). `_step` applies the Mega: swaps in the Mega form's stats, types, ability and
moves-in-effect, runs the on-entry hooks (Drought, Intimidate, ...), marks `mega_used` and removes the side's other Megas. The reward is
the HP and KO swing of the turn, the bonus above, and a static position term. Singles use the greedy `_choose_singles` (best single option, no search).
The foe's replies are computed once and shared between all our options, and the foe is assumed to Mega Evolve whenever it holds a stone
and has not used it (`foe_mega = bool(mega_calc)`).

## 3. What this means in practice
- Default (`always`): the +0.45 sits on every Mega variant of the designated mon, so the five searched joint actions are normally all
  Mega lines. "Wait a turn" is practically never searched and the bot Megas on its first chance (turn 1 when it leads).
  The exceptions: the Mega's option scores far less than another line (a switch, a protect-only turn), or the mon is not designated.
- `timed` was validated as "no worse within noise" (+0.7 pooled over 5 teams on the Battle Lab) and delays in 7.9% of the battles
  with a chance, mostly Venusaur and Inner Focus Dragonite vs Fake Out.

## 4. Known flaws
1. **The comparison is lopsided.** With `always`, the plain branch is pruned before the search sees it; with `timed`, the delay is a
   scalar tweak to the bonus, not a comparison of two searched best actions.
2. **The bonus enters the search reward.** The lasting value of the form (stats for the rest of the game) is a made-up constant
   (0.45 / 4 turns x advantage), not a value on the same scale as the HP and KO swings it competes with.
3. **Replies are shared.** The foe's predicted replies are computed once, so they cannot depend on whether we Mega (the foe cannot see it
   before the move, but the speed order and Fake Out outcome both depend on the form).
4. **Typing and ability changes are only seen through the sim of one turn.** The scorer's `danger` for the Mega option uses the Mega
   form's bulk and typing, but for the *plain* option of a mon whose Mega form has a better ability (Inner Focus -> Multiscale, a Dragon
   type that adds Ice weakness) it does not weigh what waiting avoids, apart from the special-cased flinch.
5. **Singles has no search**, so the singles Mega is the greedy argmax with the bonus (effectively always on the first turn).
6. **No Mega-holder vs Mega-holder logic** beyond the designation: which Mega to use is fixed at preview, not revisited when the foe's lead
   shows what we are facing.
