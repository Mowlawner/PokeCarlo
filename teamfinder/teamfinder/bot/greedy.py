"""Greedy one-turn-lookahead policy for Champions doubles (and singles).

Every option for each active Pokémon is scored in units of "one opposing Pokémon's
HP": expected damage fraction (capped at the target's remaining HP), a KO bonus, and
rule-based values for Protect, Fake Out, redirection, Helping Hand, speed control
(Tailwind, Trick Room, speed drops), setup, status and healing. Joint actions combine
the two slots, so focus fire, overkill, Helping Hand and spread-move ally damage are
handled together. The opponent is assumed to Mega Evolve when it can and to aim at
whichever of our Pokémon it damages most; that threat model drives Protect,
redirection and "will I survive to move" discounts.

Mega policy: only one Mega per battle. Options that Mega Evolve get the permanent value
of the Mega (better stats/ability for the rest of the game), unless a benched Mega is
clearly the better pick against this opponent (computed at team preview), in which case
the active one holds its stone.
"""

from __future__ import annotations

import itertools
import math
import random
from dataclasses import dataclass, field, replace

from poke_env.battle import AbstractBattle, DoubleBattle
from poke_env.player import BattleOrder, DefaultBattleOrder, DoubleBattleOrder, PassBattleOrder, SingleBattleOrder

from ..calc import SEMI_INVULNERABLE, DamageResult, parental_bond_applies, priority_blocked
from ..dex import Dex, to_id
from ..pool import CandidatePool
from ..teams import PokemonSet, Team
from . import hazards
from . import lead as lead_mod
from . import rules
from .state import BattleView, MonView, SetGuesser, is_trapped, perish_counter

KO_BONUS = 0.6
TWO_TURN_DELAY = 0.75     # a charge-turn move's damage lands next turn: foes can switch, Protect (Fly / Dig / Dive) or KO the user first
TWO_TURN_DODGE = 0.8      # share of the attacks from foes that move after the charging user which it dodges (they mostly miss)
GLAIVE_NEXT = 0.5         # Glaive Rush: share of next turn's expected incoming damage that lands before the user's next move
CONTRARY_STAGE = 0.12     # value of each stage a Contrary user gains from a self-lowering attack (Leaf Storm: +2 SpA)
FRAG_FLOOR = 0.5          # lead fragility counts only damage above this share of max HP
DISGUISE_CHIP = 1 / 8     # a hit that pops Disguise still costs the user this share of max HP
DISGUISE_POP = 0.12       # extra value of removing the shield (the next hit on it will land in full)
MEGA_BASE = 0.25          # value of the Mega's permanent upgrade beyond this turn
ROBUST_TEMP = 0.15        # robust preview: softmax temperature of how plausible each of the other side's brings is
ROBUST_WORST = 0.5        # robust preview: weight of the worst quarter of their brings (the rest is the plausibility-weighted mean)
BEATUP_PERSIST = 1.5      # turns the partner's Justified Attack boosts keep paying after the Beat Up turn
BEATUP_HIT_COST = 0.02    # HP share the partner loses per Beat Up hit (a hit is a few percent)
# bring-score term weights fitted on measured win rates of every bring of 24 teams x 12 Battle Lab opponents (results/2026-12-11-lead-scorer.md)
BRING_WEIGHTS_FIT = {"cover": 0.56, "avg": 1.0, "mega": 0.35, "support": 0.10, "synergy": 1.0, "extra": 1.0}
MEGA_TEMPO = 0.10         # timed Mega: small pull toward evolving now (ties go to the Mega)
MEGA_HORIZON = 4.0        # timed Mega: turns of advantage the evolution is worth if the holder is still around
MEGA_ADV_FLOOR = 0.03     # ... and the least per-turn advantage assumed (stat gains are never zero)
FLINCH_COST = 0.4         # timed Mega: value of the turn a Fake Out flinch would waste
MEGA_COMPARE_MARGIN = 0.03  # mega_compare: the plain line must beat the best Mega line by this much (reward units: HP fractions) to wait
HOLD_PENALTY = 1.0        # a non-designated Mega holds its stone while the designated one can still use it
SWITCH_COST = 0.25
PROTECT_COST = 0.05
FOE_PROTECT_P = 0.2       # chance a foe with an unused Protect protects this turn
PROTECT_FACTOR = 0.5      # Protect delays damage rather than preventing it ...
PROTECT_TEMPO = 0.5       # ... unless the partner removes that attacker this turn
FOE_ATTACKS_P = 0.6       # chance a foe uses a damaging move (Sucker Punch / Thunderclap)
TEMPERATURE = 0.08        # softmax temperature over joint-action values (HP-fraction units)
TOP_K = 8                 # softmax only over the best K joint actions
REDIRECT_KO = 0.3         # partner KO risk (redirectable attacks) that justifies redirection
REDIRECT_SELF_KO = 0.5    # don't redirect if this likely to be KO'd by attacks redirection can't stop
HH_KO_GAIN = 0.25         # Helping Hand must raise the partner's KO chance by this much ...
NO_ATTACK = 0.15          # ... unless the user's best attack is worth less than this
FELL_STINGER_KO = 0.35    # value of +3 Atk on a KO
FEINT_BREAK = 0.4         # value per unit of protect probability Feint breaks through
UNREDIRECTABLE_ABILITIES = {"stalwart", "propellertail"}
UNREDIRECTABLE_MOVES = {"snipeshot"}
WEATHER_SETTERS = {"drought": "sun", "drizzle": "rain", "sandstream": "sand", "snowwarning": "snow",
                   "megasol": "sun"}
WEATHER_ABUSERS = {"sun": {"chlorophyll", "solarpower", "protosynthesis", "flowergift", "harvest"},
                   "rain": {"swiftswim", "raindish", "dryskin", "hydration"},
                   "sand": {"sandrush", "sandforce", "sandveil"},
                   "snow": {"slushrush", "icebody", "snowcloak"}}
SUPPORT_MOVES = {"followme": 0.2, "ragepowder": 0.2, "tailwind": 0.15, "trickroom": 0.15, "fakeout": 0.15,
                 "helpinghand": 0.05, "icywind": 0.08, "electroweb": 0.06, "wideguard": 0.06, "snarl": 0.05,
                 "partingshot": 0.06, "willowisp": 0.06, "spore": 0.12, "sleeppowder": 0.08, "encore": 0.04,
                 "auroraveil": 0.12, "reflect": 0.06, "lightscreen": 0.06, "strengthsap": 0.04, "lifedew": 0.03}
SUPPORT_ABILITIES = {"intimidate": 0.15, "friendguard": 0.08, "prankster": 0.05, "hospitality": 0.03}

SPREAD_FOES = {"allAdjacentFoes"}
SPREAD_ALL = {"allAdjacent"}
SINGLE_TARGET = {"normal", "any", "adjacentFoe", "randomNormal"}
# single-target status moves that are meant for the partner (the others, e.g. Parting Shot or Hypnosis, are enemy moves)
ALLY_STATUS_OK = {"healpulse", "floralhealing", "instruct", "helpinghand", "coaching", "acupressure", "aromaticmist", "lifedew", "junglehealing", "lunarblessing", "decorate", "afteryou", "allyswitch"}
PARTING_FOE_SHARE = 0.10   # of Parting Shot's 0.25 flat value, what the foe's -1 Atk/SpA is worth (the rest is the pivot)
DROP_PERSIST = 1.5         # turns a stat drop on the staying partner is expected to matter (ally_cost without ally_stay)
DROP_FUTURE = 2.0          # ally_stay: turns the drop would matter if the holder is sure to stay in; scaled by P(it survives) and P(it stays)
DROP_LEAVE_P = 0.15        # chance a staying partner switches out on a later turn (a stat drop resets on switch-out)
PIVOT_MOVES = {"uturn", "voltswitch", "flipturn", "partingshot", "teleport", "batonpass", "shedtail", "chillyreception"}
# preview_speed = "ko" (bring scorer; protocol benchmarks/preregistered/speed_scorer_protocol.md): a member that moves first and
# likely OHKOs takes the foe's hit only partly; Moxie and pivot moves get a modest value. "flat" = the old +0.1 speed edge.
KO_DISCOUNT = 0.8          # dfn x (1 - KO_DISCOUNT x P(first-strike OHKO)); the rest: switches, Protect, Sash, foe priority
MOXIE_VALUE = 0.10         # off += MOXIE_VALUE x P(first-strike OHKO) for a Moxie member
PREVIEW_PIVOTS = {"uturn", "flipturn", "voltswitch"}
PIVOT_VALUE = 0.10         # support term (Fake Out is 0.15)
# "ko" passed the pre-registered "doesn't drop" check (results/2026-12-15-speed-scorer.md) but is neutral on average and costs
# Takeout 2.7 points, so it stays opt-in (search-d1-allystay-ko); flat is the default in both formats.
PREVIEW_SPEED_DEFAULT = {"singles": "flat", "doubles": "flat"}
# choice_lock (protocol benchmarks/preregistered/choice_lock_protocol.md): with a Choice item, a move is a commitment. Every move
# option is charged the expected value lost next turn by being locked into it (vs choosing freely), against the foe that is
# likely to be in front of it: the same foe, or a switch-in / replacement from the foe's bench, where the worst one for us
# counts half. The charge is capped at what getting out costs (LOCK_EXIT) and scaled by the chance the user is still in next
# turn. When already locked, the same charge lands on staying in, and switching compares against the locked move's damage.
CHOICE_ITEMS = {"choiceband", "choicespecs", "choicescarf"}
# revenge (singles bring scorer; protocol benchmarks/preregistered/revenge_scorer_protocol.md): a bring is credited for answering
# the foe's fast threats once they are weakened. rk(i, j) = P(member i KOs foe j from REVENGE_HP of its max HP before j moves:
# i outspeeds j, Mega included, a tie counts half, or the move has priority); w_j = j's speed threat to our six = mean over our
# members k of [j moves first vs k] x min(1, j's best damage into k). Term = weight x mean_j w_j x max_{i in bring} rk(i, j).
REVENGE_HP = 0.5
REVENGE_WEIGHT = 0.5       # the "revenge" bring part when the term is on
REVENGE_DEFAULT = {"singles": 0.0, "doubles": 0.0}
# singles support weights (protocol benchmarks/preregistered/singles_support_protocol.md): derived from logged games, fixed
# before the validation; they replace the doubles-tuned values of these four entries when `singles_support` is on in singles.
SINGLES_SUPPORT_MOVES = {"fakeout": 0.19, "auroraveil": 0.16, "trickroom": 0.0}
SINGLES_SUPPORT_ABILITIES = {"intimidate": 0.08}
LOCK_FOE_SWITCH = 0.3      # chance the current foe (if it survives) is replaced by a bench member before our next move
LOCK_WORST = 0.5           # bench switch-ins: weight of the worst one for the locked move (the rest is the bench mean)
LOCK_EXIT = 0.35           # cap on the charge: a bad lock is escaped by switching (SWITCH_COST + the free hit the switch-in takes)
LOCK_FREE = {"trick", "switcheroo"}     # these pass the Choice item on: no lock
# singles: passed the powered pre-registered test (results/2026-12-15-choice-lock-power.md, +0.8 [+0.3, +1.2]);
# doubles: off until a matching doubles test passes (the 2026-12-15 doubles check was neutral)
CHOICE_LOCK_DEFAULT = {"singles": True, "doubles": False}
DROP_BLOCKED = {"clearbody", "whitesmoke", "fullmetalbody", "mirrorarmor"}   # no drop lands (Mirror Armor bounces it)
REDIRECT = {"followme", "ragepowder", "spotlight"}
SETUP_VALUE = {"swordsdance": 0.3, "nastyplot": 0.3, "calmmind": 0.25, "dragondance": 0.35, "quiverdance": 0.35,
               "bulkup": 0.25, "coil": 0.25, "shellsmash": 0.4, "clangoroussoul": 0.35, "irondefense": 0.1,
               "agility": 0.15, "workup": 0.15, "growth": 0.2, "victorydance": 0.35, "tidyup": 0.3,
               "bellydrum": 0.3, "geomancy": 0.4, "cosmicpower": 0.1, "amnesia": 0.1, "acidarmor": 0.1}
HEAL_FRAC = {"recover": 0.5, "roost": 0.5, "slackoff": 0.5, "softboiled": 0.5, "milkdrink": 0.5,
             "moonlight": 0.5, "morningsun": 0.5, "synthesis": 0.5, "shoreup": 0.5, "strengthsap": 0.4,
             "lifedew": 0.25, "junglehealing": 0.25, "lunarblessing": 0.25, "wish": 0.5}
SLEEP_IMMUNE_ABILITIES = {"insomnia", "vitalspirit", "sweetveil", "comatose", "purifyingsalt"}
SPEED_ABUSERS = {"swiftswim", "chlorophyll", "sandrush", "slushrush"}


@dataclass
class Option:
    slot: int
    order: SingleBattleOrder
    kind: str                               # move | switch | pass | default
    move: str | None = None
    mega: bool = False
    dmg: dict[int, tuple[float, float]] = field(default_factory=dict)   # foe slot -> (E[frac], P(KO))
    ally_dmg: float = 0.0
    misc: float = 0.0
    protects: bool = False
    redirect_move: str | None = None        # Follow Me / Rage Powder (valued with the partner's option)
    helping: bool = False
    setup: bool = False
    hh_dmg: dict[int, tuple[float, float]] = field(default_factory=dict)  # dmg if the partner Helping Hands
    switch_to: object = None
    blocks: dict[int, float] = field(default_factory=dict)   # Protect: foe slot -> threat it blocks
    speed_setter: bool = False              # Tailwind / Trick Room that changes the turn order
    setup_raw: float = 0.0                  # setup move's value if the user were safe
    setup_got: float = 0.0                  # ... and what was counted after the danger discount
    beatup_ally: bool = False               # Beat Up aimed at a Justified partner: worthless if the partner protects
    sim_dup: float = 0.0                    # part of `misc` the search simulates itself (charge-turn dodge, Glaive Rush this turn, self boosts)
    ally_drop: tuple | None = None          # Parting Shot at the partner: (persistent cost, lost share per attack category, user moves first[, stay model])


@dataclass
class PreviewInfo:
    mega_value: dict[str, float]            # own team-sheet species id -> Mega matchup value
    designated: str | None = None           # the one Mega to use this battle (team-sheet species id)


def me_is_dead(v) -> bool:
    return v is None or v.hp_frac <= 0


class GreedyPolicy:
    name = "greedy"
    _setup_seen = None

    def __init__(self, dex: Dex, prior: CandidatePool, *, seed: int | None = None,
                 temperature: float = TEMPERATURE, switch_cost: float = SWITCH_COST,
                 protect_factor: float = PROTECT_FACTOR, belief: str = "sample",
                 lead_aware: bool = True, preview_mode: str = "best", ally_status: bool = True,
                 ally_cost: bool = False, ally_stay: bool = False, mega_timing: str = "always", bring_weights: str = "old",
                 disguise_preview: float = 0.0, lead_fragility: float = 0.0, bring_punish: float | None = None, lead_weak: float = 0.0,
                 mega_compare: bool = False, mega_margin: float = MEGA_COMPARE_MARGIN, preview_speed: str | None = None,
                 choice_lock: bool | None = None, revenge: float | None = None, singles_support: bool = False):
        self.singles_support = singles_support  # singles only: the four support values derived from singles logs (SINGLES_SUPPORT_*)
        self.revenge = revenge                  # revenge-kill bring term weight; None = the format's default (REVENGE_DEFAULT)
        self.choice_lock = choice_lock          # True | False | None (the format's default, CHOICE_LOCK_DEFAULT)
        self.preview_speed = preview_speed      # "flat" | "ko" | None (the format's default, PREVIEW_SPEED_DEFAULT)
        self.mega_compare = mega_compare        # search policies, doubles: no Mega bonus; the search compares the best Mega line with the best plain line (see SearchPolicy._search)
        self.mega_margin = mega_margin          # ... and waits only when the plain line is better by more than this
        self._cmp_ok = False                    # set while scoring: the designated Mega can evolve this turn
        self.lead_weak = lead_weak              # lead pair: per foe, (1-w) x the better member's matchup + w x the weaker member's (0: best member only)
        self.lead_fragility = lead_fragility    # lead pair penalty: lead-weighted damage above FRAG_FLOOR each lead member is expected to take (0: off)
        self.bring_punish = lead_mod.W_BRING_PUNISH if bring_punish is None else bring_punish
        self.disguise_preview = disguise_preview    # preview matchups: share of an intact-Disguise target's damage that lands as full busted-form hits (0: treated as untouchable)
        assert bring_weights in ("old", "fit")
        self.bring_weights = bring_weights
        assert mega_timing in ("always", "timed")
        assert preview_mode in ("best", "robust")
        self.ally_cost = ally_cost              # price Parting Shot at the partner: it loses the foe drop and the partner takes -1 Atk/SpA (see _ally_drop_cost)
        self.mega_timing = mega_timing          # "timed": Mega now or later is priced by the form's real gain and the risk of losing it (see _mega_bonus)
        self._mega_seen: dict = {}
        self.mega_events: list[dict] = []       # one row per turn the designated Mega could evolve: did it, advantage, risk
        self.ally_stay = ally_stay              # with ally_cost: charge the drop by how long its holder is expected to stay in (see _ally_drop_cost)
        self.ally_status = ally_status          # False: never aim a harmful single-target status move (Parting Shot, Hypnosis ...) at the partner
        self.preview_mode = preview_mode        # "robust": score brings, leads and the Mega against several plausible brings of the other side
        self.lead_aware = lead_aware            # Intimidate / Fake Out / priority / redirection terms at preview
        self.switch_cost = switch_cost          # variants used to check that teams don't exploit
        self.protect_factor = protect_factor    # the default bot's switching / Protect habits
        self.dex = dex
        self.guesser = SetGuesser(prior, belief=belief, seed=None if seed is None else seed + 7919)
        self.rng = random.Random(seed)
        self.temperature = temperature
        self.own_sets: dict[str, PokemonSet] = {}
        self.preview: dict[str, PreviewInfo] = {}
        self.failures = 0          # decisions that fell back to a random move
        self._no_attack: dict[int, bool] = {}
        self._redir: dict[tuple[int, str], tuple[float, float, float]] = {}
        self.trace: list[str] | None = None   # set to [] to record decisions (debugging)
        self.hazard_model = True    # singles entry-hazard terms (bot/hazards.py); False = `~nohazards` (A/B tests)
        self.beatup_combo = False   # Beat Up at a Justified partner (move value + bring/lead combo): opt-in `~beatup`, off
                                    # by default since it cost its 4 teams -7.4 [-9.2, -5.6] (results/2026-12-26-defaults-audit.md)

    # ---- policy API
    def on_team(self, team: Team) -> None:
        self.own_sets = {to_id(s.species): s for s in team.sets}

    # ---- per-battle randomness (common random numbers): each battle gets its own generators from a given seed, so
    # a battle's sampled choices don't depend on what other battles on the same policy drew, or in which order
    def begin_battle(self, tag: str, seed: int) -> None:
        self._battle_rngs = getattr(self, "_battle_rngs", {})
        self._battle_rngs[tag] = (random.Random(seed), random.Random(seed + 1), random.Random(seed + 2))

    def end_battle(self, tag: str) -> None:
        """Free this battle's per-battle state (generators, preview info, lab-bring record) once it is over."""
        getattr(self, "_battle_rngs", {}).pop(tag, None)
        self.preview.pop(tag, None)
        own = getattr(self, "own_bring", None)
        if own:
            own.pop(tag, None)

    def focus(self, tag: str) -> None:
        """Switch the policy's generators to this battle's (decisions are synchronous, so no interleaving)."""
        rngs = getattr(self, "_battle_rngs", {}).get(tag)
        if rngs is None:
            return
        self.rng, self.guesser.rng = rngs[0], rngs[1]
        if hasattr(self, "sim_rng"):
            self.sim_rng = rngs[2]

    def teampreview(self, battle: AbstractBattle, bring: int) -> str:
        from ..battle import preview_order
        self.focus(battle.battle_tag)
        return preview_order(battle, self._preview_choice(battle, bring))

    def choose_move(self, battle: AbstractBattle) -> BattleOrder:
        self.focus(battle.battle_tag)
        try:
            view = BattleView.build(battle, self.dex, self.guesser, self.own_sets)
            if isinstance(battle, DoubleBattle):
                self._mega_seen = {}
                order = self._choose_doubles(battle, view)
                self._log_mega(battle, view, order)
                return order
            return self._choose_singles(battle, view)
        except Exception:   # never forfeit a game over a policy bug; fall back to a legal move
            self.failures += 1
            import logging
            logging.getLogger(__name__).exception("greedy policy failed; random fallback")
            from poke_env.player import Player
            return Player.choose_random_move(battle)

    MEGA_LOG: list | None = None

    def _log_mega(self, battle, view: BattleView, order) -> None:
        """One row per turn the designated Mega could evolve: whether it did (for the delay counts and example turns)."""
        info = self.preview.get(battle.battle_tag)
        if not info or not info.designated or not hasattr(order, "first_order"):
            return
        for i, single in enumerate((order.first_order, order.second_order)):
            m = view.me[i] if i < len(view.me) else None
            if m is None or not m.mega_calc or not battle.can_mega_evolve[i] or to_id(m.set.species) != info.designated:
                continue
            adv, lost, flinch, bonus = self._mega_seen.get(i, (None, None, None, None))
            row = {"battle": battle.battle_tag, "turn": battle.turn, "mon": m.set.species,
                   "now": bool(getattr(single, "mega", False)), "advantage": adv, "p_lost": lost,
                   "flinch": flinch, "bonus": bonus, "compare": getattr(self, "last_mega", None),
                   "foes": sorted(p.species for p in (getattr(battle, "opponent_active_pokemon", None) or []) if p is not None)}
            self.mega_events.append(row)
            if GreedyPolicy.MEGA_LOG is not None:       # experiments: one shared list across policy instances
                GreedyPolicy.MEGA_LOG.append({**row, "policy": self.name})

    # ==================================================================== team preview
    def _preview_choice(self, battle: AbstractBattle, bring: int) -> list[int]:
        # poke-env lists a regional forme twice at preview ("p1: Samurott" and, last, a duplicate "Samurott-Hisui"): the
        # request's slots are the first team_size entries, and slot 7 does not exist
        mine = list(battle.team.values())[:self.dex.format.team_size]
        foes = list(battle.teampreview_opponent_team)
        view = BattleView(battle, self.dex, self.guesser, self.own_sets)
        my_views = [view._own(p, None, can_mega=True) for p in mine]
        foe_views = [view._opp(p, None) for p in foes]
        n, m = len(my_views), len(foe_views)
        off = [[0.0] * m for _ in range(n)]
        dfn = [[0.0] * m for _ in range(n)]
        mega_gain = [0.0] * n
        mega_match = [0.0] * n      # Mega forme's matchup vs the opponent's six
        mega_term = [[0.0] * m for _ in range(n)]
        ko_mode = self._preview_speed_mode() == "ko"
        for i, a in enumerate(my_views):
            for j, b in enumerate(foe_views):
                off[i][j], dfn[i][j], o_base, o_mega, d_base, d_mega, mega_speed = self._preview_pair(view, a, b, ko_mode)
                if a.mega_calc:
                    mega_gain[i] += ((o_mega - o_base) + (d_base - d_mega)) / m
                    mega_match[i] += (o_mega + mega_speed - 0.7 * d_mega) / m
                    mega_term[i][j] = o_mega + mega_speed - 0.7 * d_mega
        matchup = [[off[i][j] - 0.7 * dfn[i][j] for j in range(m)] for i in range(n)]
        robust, foe_w = None, None
        if self.preview_mode == "robust":
            robust, foe_w = self._robust_preview(matchup, off, dfn, n, m, min(bring, n))
            for i in range(n):
                if my_views[i].mega_calc:
                    mega_match[i] = sum(foe_w[j] * mega_term[i][j] for j in range(m))
        mega_ids = [i for i in range(n) if my_views[i].mega_calc]
        mega_value = {i: MEGA_BASE + mega_match[i] for i in mega_ids}
        intimidators = any(f.calc.ability == "intimidate" for f in foe_views)

        support = [self._preview_support(v, ko_mode) for v in my_views]
        rv_w = self._revenge_weight()
        rk, threat_w = self._revenge_tables(view, my_views, foe_views, dfn) if rv_w > 0 else (None, None)
        hazard_setters = [set(v.moves) & set(hazards.SETTERS) if self.hazard_model else set() for v in my_views]
        weather_of = [self._weather_roles(v) for v in my_views]

        def parts(sub: tuple[int, ...]) -> dict[str, float]:
            if robust is not None:
                cover, avg = robust[sub], 0.0
            else:
                cover = sum(max(matchup[i][j] for i in sub) for j in range(m)) / m
                avg = sum(sum(matchup[i]) / m for i in sub) / len(sub)
            megas = sorted((mega_value[i] for i in sub if i in mega_value), reverse=True)
            # Mega optionality: the best Mega counts fully, a second gives a choice, a third a little more
            mega_term = sum(v * w for v, w in zip(megas, (1.0, 0.35, 0.15)))
            sup = sorted((support[i] for i in sub), reverse=True)
            synergy = 0.0
            for w in {"sun", "rain", "sand", "snow"}:
                if any(w in weather_of[i][0] for i in sub):
                    synergy += 0.15 * sum(1 for i in sub if w in weather_of[i][1])
            extra = lead_mod.bring_extra(sub, tr, pressure, self.bring_punish) if self.lead_aware else 0.0
            out = {"cover": cover, "avg": 0.5 * avg, "mega": 0.5 * mega_term, "support": sum(sup[:2]) + 0.5 * sum(sup[2:]),
                   "synergy": synergy, "extra": extra}
            if rk is not None:
                out["revenge"] = rv_w * sum(threat_w[j] * max(rk[i][j] for i in sub) for j in range(m)) / m
            if self.bring_weights == "fit":
                out = {k: v * BRING_WEIGHTS_FIT.get(k, 1.0) for k, v in out.items()}
            return out

        def subset_value(sub: tuple[int, ...]) -> float:
            return sum(parts(sub).values())

        pressure = lead_mod.foe_pressure(self.dex, foe_views)
        tr = [lead_mod.traits(self.dex, v) for v in my_views]
        if not self.beatup_combo:
            tr = [replace(t, beatup=False) for t in tr]
        offavg = [sum(off[i]) / m for i in range(n)]
        dfnavg = [sum(dfn[i]) / m for i in range(n)]
        bring = min(bring, n)
        best = max(itertools.combinations(range(n), bring), key=subset_value)
        if self.trace is not None:      # the score breakdown of the best few brings (debugging, results/ notes)
            top = sorted(itertools.combinations(range(n), bring), key=subset_value, reverse=True)[:6]
            self.trace.append("preview " + "; ".join(
                f"{[my_views[i].set.species for i in sub]} {subset_value(sub):.3f} "
                + " ".join(f"{k}={v:.3f}" for k, v in parts(sub).items()) for sub in top))
        brought_megas = [i for i in best if i in mega_value]
        designated = max(brought_megas, key=lambda i: mega_value[i]) if brought_megas else None
        self.preview[battle.battle_tag] = PreviewInfo(
            {to_id(my_views[i].set.species): v for i, v in mega_value.items()},
            to_id(my_views[designated].set.species) if designated is not None else None)
        if self.dex.format.doubles and bring >= 2:
            def pair_term(pair, j):
                a, b = matchup[pair[0]][j], matchup[pair[1]][j]
                return max(a, b) - self.lead_weak * (max(a, b) - min(a, b))

            def lead_value(pair: tuple[int, int], brought: tuple[int, ...] | None = None) -> float:
                brought = best if brought is None else brought
                megas_in = [i for i in brought if i in mega_value]
                desig = max(megas_in, key=lambda i: mega_value[i]) if megas_in else None
                if foe_w is not None:      # weight foes by how likely they are to be brought and to lead
                    lw = [foe_w[j] * (1.0 + pressure.lead_p[j]) for j in range(m)]
                    z = sum(lw) or 1.0
                    v = sum(lw[j] * pair_term(pair, j) for j in range(m)) / z
                else:
                    v = sum(pair_term(pair, j) for j in range(m)) / m
                for i in pair:
                    mv = my_views[i].moves
                    v += 0.15 * ("fakeout" in mv) + 0.1 * bool({"tailwind", "trickroom"} & set(mv))
                    if not self.lead_aware and intimidators and my_views[i].calc.ability in ("competitive", "defiant"):
                        v += 0.1
                if self.lead_aware:
                    v += lead_mod.lead_extra(pair, brought, tr, pressure, offavg, dfnavg)
                v += 0.15 * (desig in pair)
                if self.lead_fragility:
                    fw = [1.0 + pressure.lead_p[j] for j in range(m)]
                    fz = sum(fw) or 1.0
                    v -= self.lead_fragility * sum(fw[j] * max(0.0, dfn[i][j] - FRAG_FLOOR) for i in pair for j in range(m)) / fz
                return v
            lead = max(itertools.combinations(best, 2), key=lead_value)
            self.last_preview = {"names": [v.set.species for v in my_views], "parts": parts, "lead_value": lead_value,
                                 "matchup": matchup, "off": off, "dfn": dfn, "support": support, "mega_value": mega_value,
                                 "foes": [v.set.species for v in foe_views], "best": best}
        else:
            if self.lead_aware and m:
                lw = [1.0 + pressure.lead_p[j] for j in range(m)]       # foes that start the game (Fake Out, setup, hazards) lead more often
                if self.hazard_model:
                    lw = [x + 0.6 * bool({"stealthrock", "spikes", "toxicspikes", "stickyweb"} & set(foe_views[j].moves)) for j, x in enumerate(lw)]
                z = sum(lw)

                def lead_value(one: tuple[int], brought: tuple[int, ...] | None = None) -> float:
                    i = one[0]
                    return sum(lw[j] * matchup[i][j] for j in range(m)) / z + 0.1 * bool(hazard_setters[i])
            else:
                def lead_value(one: tuple[int], brought: tuple[int, ...] | None = None) -> float:
                    return sum(matchup[one[0]]) / max(m, 1)      # mean, not sum: same argmax, a scale comparable to doubles
            lead = max(((i,) for i in best), key=lead_value)
            self.last_preview = {"names": [v.set.species for v in my_views], "parts": parts, "lead_value": lead_value,
                                 "lead_size": 1, "matchup": matchup, "off": off, "dfn": dfn, "support": support,
                                 "mega_value": mega_value, "foes": [v.set.species for v in foe_views], "best": best}
        order = list(lead) + [i for i in best if i not in lead]
        return [i + 1 for i in order]

    def _robust_preview(self, matchup, off, dfn, n: int, m: int, bring: int):
        """Value of each of our brings against the other side's plausible brings, and how likely each foe is to be brought.

        Their bring B is weighted by how well B covers our whole six (their own preview scorer, softmax with ROBUST_TEMP);
        our bring S scores f(S, B) = coverage of B by S + half the mean matchup, and its value is half the weighted mean over B
        plus half the mean of the worst quarter of brings, so a bring that only works against one expected line loses to one
        that holds against all of them. Deterministic: no sampling."""
        k = min(bring, m)
        brings = list(itertools.combinations(range(m), k))
        theirs = [[dfn[i][j] - 0.7 * off[i][j] for i in range(n)] for j in range(m)]       # their j against our i
        g = [sum(max(theirs[j][i] for j in B) for i in range(n)) / n for B in brings]
        top = max(g)
        w = [math.exp((x - top) / ROBUST_TEMP) for x in g]
        z = sum(w)
        w = [x / z for x in w]
        foe_w = [sum(wb for wb, B in zip(w, brings) if j in B) / k for j in range(m)]
        out = {}
        worst_n = max(1, math.ceil(len(brings) / 4))
        for S in itertools.combinations(range(n), bring):
            f = []
            for B in brings:
                cover = sum(max(matchup[i][j] for i in S) for j in B) / k
                avg = sum(matchup[i][j] for i in S for j in B) / (len(S) * k)
                f.append(cover + 0.5 * avg)
            mean = sum(wb * x for wb, x in zip(w, f))
            low = sorted(f)[:worst_n]
            out[S] = (1 - ROBUST_WORST) * mean + ROBUST_WORST * sum(low) / len(low)
        return out, foe_w

    def _support_value(self, v: MonView) -> float:
        abilities = {v.calc.ability} | ({v.mega_calc.ability} if v.mega_calc else set())
        moves, abil = SUPPORT_MOVES, SUPPORT_ABILITIES
        if self.singles_support and not self.dex.format.doubles:
            moves, abil = {**SUPPORT_MOVES, **SINGLES_SUPPORT_MOVES}, {**SUPPORT_ABILITIES, **SINGLES_SUPPORT_ABILITIES}
        return (sum(moves.get(m, 0.0) for m in v.moves)
                + max((abil.get(a, 0.0) for a in abilities), default=0.0))

    def _weather_roles(self, v: MonView) -> tuple[set[str], set[str]]:
        abilities = {v.calc.ability} | ({v.mega_calc.ability} if v.mega_calc else set())
        sets = {WEATHER_SETTERS[a] for a in abilities if a in WEATHER_SETTERS}
        abuses = {w for w, abus in WEATHER_ABUSERS.items() if abilities & abus}
        if "weatherball" in v.moves:
            abuses |= {"sun", "rain", "sand", "snow"}
        return sets, abuses

    def _preview_pair(self, view: BattleView, a: MonView, b: MonView, ko_mode: bool):
        """Preview matchup terms of our member a vs foe b: (off, dfn, o_base, o_mega, d_base, d_mega, mega_speed).

        flat: off gets +0.1 when a is faster. ko: dfn x (1 - KO_DISCOUNT x P(a OHKOs b first)), Moxie adds to off."""
        o_base = self._best_frac(view, a, b, mega=False, foe_mega=bool(b.mega_calc))
        o_mega = self._best_frac(view, a, b, mega=True, foe_mega=bool(b.mega_calc)) if a.mega_calc else o_base
        d_base = self._best_frac(view, b, a, mega=bool(b.mega_calc), foe_mega=False)
        d_mega = self._best_frac(view, b, a, mega=bool(b.mega_calc), foe_mega=True) if a.mega_calc else d_base
        if ko_mode:
            p_base = self._first_ko(view, a, b, mega=False)
            p_mega = self._first_ko(view, a, b, mega=True) if a.mega_calc else p_base
            o_base, o_mega = o_base + self._moxie(a, False) * p_base, o_mega + self._moxie(a, True) * p_mega
            d_base, d_mega = d_base * (1 - KO_DISCOUNT * p_base), d_mega * (1 - KO_DISCOUNT * p_mega)
            speed_edge = mega_speed = 0.0
        else:
            speed_edge = 0.1 if (a.mega_spe if a.mega_calc else a.spe) > (b.mega_spe or b.spe) else 0.0
            mega_speed = 0.1 if a.mega_calc and a.mega_spe > (b.mega_spe or b.spe) else 0.0
        return max(o_base, o_mega) + speed_edge, min(d_base, d_mega), o_base, o_mega, d_base, d_mega, mega_speed

    def _revenge_weight(self) -> float:
        if self.dex.format.doubles:
            return 0.0                              # singles term: doubles previews are not tested by the protocol
        return REVENGE_DEFAULT["singles"] if self.revenge is None else self.revenge

    def _revenge_ko(self, view: BattleView, a: MonView, b: MonView) -> float:
        """P(a KOs b from REVENGE_HP of its max HP before b moves), the better of a's plain and Mega form: the best over a's
        damaging moves of accuracy x P(KO), counted when a outspeeds b (a tie counts half) or the move has priority."""
        foe_mega = bool(b.mega_calc)
        foe_spe = (b.mega_spe or b.spe) if foe_mega else b.spe
        tgt = b.as_calc(foe_mega)
        best = 0.0
        for mega in ([False, True] if a.mega_calc else [False]):
            my_spe = a.mega_spe if mega else a.spe
            faster = 1.0 if my_spe > foe_spe else 0.5 if my_spe == foe_spe else 0.0
            for mv in a.moves:
                data = self.dex.moves.get(mv)
                if not data or data["category"] == "Status":
                    continue
                first = 1.0 if data.get("priority", 0) > 0 else faster
                if first <= best:
                    continue
                res = view.dmg(a, b, mv, atk_mega=mega, dfn_mega=foe_mega)
                if res.disguised or not res.rolls:
                    continue
                best = max(best, first * _accuracy(data, a.as_calc(mega), view) * res.ko_chance(max(1, round(REVENGE_HP * tgt.max_hp))))
        return best

    def _revenge_tables(self, view: BattleView, my_views, foe_views, dfn) -> tuple[list[list[float]], list[float]]:
        """(rk[i][j], w[j]) for the revenge bring term: our member i revenge-KOs foe j; foe j's speed threat to our six."""
        rk = [[self._revenge_ko(view, a, b) for b in foe_views] for a in my_views]
        w = []
        for j, b in enumerate(foe_views):
            b_spe = (b.mega_spe or b.spe) if b.mega_calc else b.spe
            tot = 0.0
            for k, a in enumerate(my_views):
                first = 1.0 if b_spe > a.spe else 0.5 if b_spe == a.spe else 0.0
                tot += first * min(1.0, dfn[k][j])
            w.append(tot / max(len(my_views), 1))
        return rk, w

    def _preview_support(self, v: MonView, ko_mode: bool) -> float:
        """Support term at preview; the ko mode adds PIVOT_VALUE for U-turn / Flip Turn / Volt Switch."""
        return self._support_value(v) + (PIVOT_VALUE if ko_mode and PREVIEW_PIVOTS & set(v.moves) else 0.0)

    def _preview_speed_mode(self) -> str:
        if self.preview_speed:
            return self.preview_speed
        return PREVIEW_SPEED_DEFAULT["doubles" if self.dex.format.doubles else "singles"]

    @staticmethod
    def _moxie(a: MonView, mega: bool) -> float:
        return MOXIE_VALUE if (a.mega_calc if mega and a.mega_calc else a.calc).ability == "moxie" else 0.0

    def _first_ko(self, view: BattleView, a: MonView, b: MonView, *, mega: bool) -> float:
        """P(a OHKOs b from full HP before b moves): the best over a's damaging moves of accuracy x P(OHKO from the rolls),
        counted when a outspeeds b (a tie counts half) or the move has positive priority. An intact Disguise is never OHKO'd."""
        foe_mega = bool(b.mega_calc)
        my_spe = a.mega_spe if mega and a.mega_calc else a.spe
        foe_spe = (b.mega_spe or b.spe) if foe_mega else b.spe
        faster = 1.0 if my_spe > foe_spe else 0.5 if my_spe == foe_spe else 0.0
        tgt = b.as_calc(foe_mega)
        best = 0.0
        for mv in a.moves:
            data = self.dex.moves.get(mv)
            if not data or data["category"] == "Status":
                continue
            first = 1.0 if data.get("priority", 0) > 0 else faster
            if first <= 0:
                continue
            res = view.dmg(a, b, mv, atk_mega=mega, dfn_mega=foe_mega,
                           spread=self.dex.format.doubles and data["target"] in SPREAD_FOES | SPREAD_ALL)
            if res.disguised:
                continue
            best = max(best, first * _accuracy(data, a.as_calc(mega), view) * res.ko_chance(tgt.max_hp))
        return best

    def _best_frac(self, view: BattleView, a: MonView, b: MonView, *, mega: bool, foe_mega: bool,
                   moves: tuple[str, ...] | None = None) -> float:
        best = 0.0
        tgt = b.as_calc(foe_mega)
        for mv in (a.moves if moves is None else moves):
            data = self.dex.moves.get(mv)
            if not data or data["category"] == "Status":
                continue
            res = view.dmg(a, b, mv, atk_mega=mega, dfn_mega=foe_mega,
                           spread=self.dex.format.doubles and data["target"] in SPREAD_FOES | SPREAD_ALL)
            if res.disguised:
                if not self.disguise_preview:
                    continue
                bres = view.dmg(a, b.busted(), mv, atk_mega=mega, dfn_mega=foe_mega,
                                spread=self.dex.format.doubles and data["target"] in SPREAD_FOES | SPREAD_ALL)
                share = self.disguise_preview
                best = max(best, min(1.0, share * bres.mean * _accuracy(data, a.as_calc(mega), view) / max(tgt.max_hp, 1)
                                     + (1 - share) * DISGUISE_CHIP))
                continue
            best = max(best, min(1.0, res.mean * _accuracy(data, a.as_calc(mega), view) / max(tgt.max_hp, 1)))
        return best

    # ==================================================================== threat model
    def _best_threat(self, view: BattleView, foe: MonView, me: MonView, my_abilities, foe_mega: bool) -> tuple:
        """(E[frac], P(KO), priority, is_spread) of `foe`'s best move into `me`.

        A foe in the middle of a two-turn move (Phantom Force, Fly, Dig, Dive) is locked into it this turn."""
        best = (0.0, 0.0, 0, False)
        moves = foe.moves
        if foe.calc.invuln and getattr(foe.poke, "preparing_move", None) is not None:
            moves = (foe.poke.preparing_move.id,)
        for mv in moves:
            data = self.dex.moves.get(mv)
            if not data or data["category"] == "Status":
                continue
            spread_move = data["target"] in SPREAD_FOES | SPREAD_ALL
            spread = view.dex.format.doubles and spread_move and sum(1 for x in view.me if x) > 1
            if priority_blocked(data, foe.as_calc(foe_mega), me.calc, my_abilities, view.field_against(me)):
                continue    # Queenly Majesty / Armor Tail / Dazzling / Psychic Terrain on our side
            res = view.dmg(foe, me, mv, atk_mega=foe_mega, spread=spread)
            if not res.rolls or res.disguised:
                continue
            acc = _accuracy(data, foe.as_calc(foe_mega), view)
            frac = min(1.0, res.mean * acc / max(me.calc.cur_hp, 1))
            ko = res.ko_chance(me.calc.cur_hp) * acc
            if frac + ko > best[0] + best[1]:
                best = (frac, ko, data.get("priority", 0), spread_move)
        return best

    def _threats(self, view: BattleView) -> dict:
        """threat[(j, i)] = (E[frac], P(KO), priority, is_spread) of foe j's best move into my slot i.

        A foe that might be a hidden Illusion user (Zoroark) is a mix of the displayed Pokemon and it."""
        out = {}
        my_abilities = [m.calc.ability for m in view.me if m]
        for j, foe in enumerate(view.opp):
            if not foe:
                continue
            foe_mega = bool(foe.mega_calc)
            q = view.illusion_q(j)
            zoro = view.illusion_view(j) if q > 0 else None
            for i, me in enumerate(view.me):
                if not me:
                    continue
                best = self._best_threat(view, foe, me, my_abilities, foe_mega)
                if zoro is not None:
                    zb = self._best_threat(view, zoro, me, my_abilities, False)
                    best = ((1 - q) * best[0] + q * zb[0], (1 - q) * best[1] + q * zb[1],
                            best[2] if q < 0.5 else zb[2], best[3])
                out[(j, i)] = best
        return out

    def _target_probs(self, view: BattleView, threats: dict) -> dict:
        probs = {}
        for j, foe in enumerate(view.opp):
            if not foe:
                continue
            mine = [i for i, m in enumerate(view.me) if m]
            if len(mine) == 1:
                probs[(j, mine[0])] = 1.0
                continue
            vals = {i: threats.get((j, i), (0, 0, 0, False)) for i in mine}
            locked = self._charge_target(view, foe)
            if locked is not None and locked in mine:       # its two-turn move already picked a target
                for i in mine:
                    probs[(j, i)] = 1.0 if i == locked else 0.0
                continue
            if any(v[3] and v[0] > 0 for v in vals.values()):
                for i in mine:
                    probs[(j, i)] = 1.0     # spread move: hits everyone
                continue
            tot = sum(v[0] + v[1] for v in vals.values()) or 1.0
            for i in mine:
                probs[(j, i)] = max(0.2, (vals[i][0] + vals[i][1]) / tot)
        return probs

    @staticmethod
    def _charge_target(view: BattleView, foe: MonView) -> int | None:
        """Our slot a charging foe's two-turn move is aimed at, if poke-env knows it."""
        if not foe.calc.invuln:
            return None
        tgt = getattr(foe.poke, "preparing_target", None)
        for i, m in enumerate(view.me):
            if m is not None and tgt is m.poke:
                return i
        return None

    def _danger(self, view: BattleView, threats, probs, i: int, my_prio: int, mega: bool) -> float:
        """P(my slot i is KO'd before it acts)."""
        me = view.me[i]
        alive = 1.0
        for j, foe in enumerate(view.opp):
            if not foe:
                continue
            frac, ko, prio, _ = threats.get((j, i), (0, 0, 0, False))
            first = view.moves_first(foe, me, prio, my_prio, a_mega=bool(foe.mega_calc), b_mega=mega)
            alive *= 1 - probs.get((j, i), 0) * ko * first
        return 1 - alive

    def _redirect_ctx(self, view: BattleView, threats, probs, r: int, move: str) -> tuple[float, float, float]:
        """For redirector slot r: (partner's KO risk from redirectable attacks, partner's redirectable
        incoming threat, redirector's KO risk from attacks redirection can't stop)."""
        p = 1 - r
        partner_alive, threat_p = 1.0, 0.0
        self_alive = 1.0
        me = view.me[r]
        for j, foe in enumerate(view.opp):
            if not foe:
                continue
            fc = foe.as_calc(bool(foe.mega_calc))
            immune = fc.ability in UNREDIRECTABLE_ABILITIES or (
                move == "ragepowder" and ("Grass" in fc.types or fc.ability == "overcoat" or fc.item == "safetygoggles"))
            tp = threats.get((j, p))
            if tp and not tp[3] and not immune:
                partner_alive *= 1 - probs.get((j, p), 0) * tp[1]
                threat_p += probs.get((j, p), 0) * (tp[0] + KO_BONUS * tp[1])
            # attacks that still reach the redirector's partner don't matter here; what can KO *me* anyway?
            for mv in foe.moves:
                data = self.dex.moves.get(mv)
                if not data or data["category"] == "Status":
                    continue
                spread_move = data["target"] in SPREAD_FOES | SPREAD_ALL
                if not (spread_move or immune or mv in UNREDIRECTABLE_MOVES):
                    continue
                res = view.dmg(foe, me, mv, atk_mega=bool(foe.mega_calc),
                               spread=spread_move and sum(1 for x in view.me if x) > 1)
                if res.rolls and not res.disguised:
                    self_alive *= 1 - res.ko_chance(me.calc.cur_hp) * _accuracy(data, fc, view) * 0.5
        return 1 - partner_alive, threat_p, 1 - self_alive

    def _incoming(self, threats, probs, i: int) -> float:
        return sum(probs.get((j, i), 0) * (t[0] + KO_BONUS * t[1]) for (j, ii), t in threats.items() if ii == i)

    def _foe_weight(self, view: BattleView, threats, probs, j: int) -> float:
        return 0.5 + sum(probs.get((j, i), 0) * (t[0] + t[1]) for (jj, i), t in threats.items() if jj == j)

    # ==================================================================== options
    def _options(self, battle: AbstractBattle, view: BattleView, i: int, threats, probs, weights) -> list[Option]:
        doubles = isinstance(battle, DoubleBattle)
        me = view.me[i]
        moves = battle.available_moves[i] if doubles else battle.available_moves
        switches = battle.available_switches[i] if doubles else battle.available_switches
        can_mega = (battle.can_mega_evolve[i] if doubles else battle.can_mega_evolve) and me and me.mega_calc
        force = (battle.force_switch[i] if doubles else battle.force_switch)
        opts: list[Option] = []
        if me is None or force:
            for sw in switches:
                opts.append(Option(i, SingleBattleOrder(sw), "switch", switch_to=sw,
                                   misc=self._switch_value(view, threats, probs, i, sw, forced=True)))
            if not opts:
                opts.append(Option(i, PassBattleOrder(), "pass"))
            return opts
        if not moves:
            return [Option(i, DefaultBattleOrder(), "default")]
        for mv in moves:
            targets = battle.get_possible_showdown_targets(mv, me.poke) if doubles else [0]
            if doubles and not self.ally_status and self.dex.moves.get(mv.id, {}).get("category") == "Status" and mv.id not in ALLY_STATUS_OK:
                targets = [t for t in targets if t > 0] or targets
            elif doubles and self.ally_cost and self.dex.moves.get(mv.id, {}).get("category") == "Status":
                # a fainted partner is no target (the move just fails); harmful single-target status moves at a live partner
                # only make sense for Parting Shot, which is priced (see _ally_drop_cost); the rest are for the partner
                live = self._ally(view, i) is not None
                targets = [t for t in targets if t > 0 or (live and (mv.id == "partingshot" or mv.id in ALLY_STATUS_OK))] or targets
            for mega in ([False, True] if can_mega else [False]):
                for t in targets:
                    o = self._move_option(battle, view, i, mv.id, t, mega, threats, probs, weights)
                    o.order = SingleBattleOrder(mv, move_target=t, mega=mega)
                    opts.append(o)
        locked = self._locked_move(me, moves)
        if not (battle.trapped[i] if doubles else battle.trapped):
            for sw in switches:
                opts.append(Option(i, SingleBattleOrder(sw), "switch", switch_to=sw,
                                   misc=self._switch_value(view, threats, probs, i, sw, locked=locked)))
        return opts

    def _choice_lock_on(self) -> bool:
        if self.choice_lock is not None:
            return self.choice_lock
        return CHOICE_LOCK_DEFAULT["doubles" if self.dex.format.doubles else "singles"]

    def _locked_move(self, me: MonView, moves) -> str | None:
        """The move a Choice item holds `me` to: the request offers only one move although it has more (choice_lock only)."""
        if not self._choice_lock_on() or me.calc.item not in CHOICE_ITEMS or len(moves) != 1 or len(me.moves) < 2:
            return None
        return moves[0].id

    def _lock_value(self, view: BattleView, me: MonView, foe: MonView, move: str, mega: bool) -> float:
        """E[frac] + KO_BONUS x P(KO) of `move` into `foe` at its current HP (0 for status moves and immunities)."""
        data = self.dex.moves.get(move)
        if not data or data["category"] == "Status":
            return 0.0
        fm = bool(foe.mega_calc)
        res = view.dmg(me, foe, move, atk_mega=mega, dfn_mega=fm,
                       spread=self.dex.format.doubles and data["target"] in SPREAD_FOES | SPREAD_ALL)
        if not res.rolls:
            return 0.0
        if res.disguised:
            return DISGUISE_CHIP + DISGUISE_POP
        acc = _accuracy(data, me.as_calc(mega), view)
        hp = max(foe.as_calc(fm).cur_hp, 1)
        return acc * (min(1.0, res.mean / hp) + KO_BONUS * res.ko_chance(hp))

    def _lock_regret(self, view: BattleView, i: int, move: str, mega: bool, p_ko: float) -> float:
        """Expected value lost on our next move by being locked into `move` instead of choosing freely.

        The foe in front of us next turn is the current one, or with chance P(KO) + (1 - P(KO)) x LOCK_FOE_SWITCH a member of
        its bench (mean regret, the worst switch-in counting LOCK_WORST). Doubles: the locked move may aim at either foe."""
        me = view.me[i]
        attacks = [m for m in me.moves if self.dex.moves.get(m, {}).get("category", "Status") != "Status"]
        foes = [f for f in view.opp if f]
        if not foes or not attacks:
            return 0.0

        def regret(fs):
            return max(0.0, max(max(self._lock_value(view, me, f, m, mega) for m in attacks) for f in fs)
                       - max(self._lock_value(view, me, f, move, mega) for f in fs))

        r_cur = regret(foes)
        bench = [b for b in view.opp_bench if b.hp_frac > 0]
        if not bench:
            return r_cur
        rs = [regret([b]) for b in bench]
        r_bench = LOCK_WORST * max(rs) + (1 - LOCK_WORST) * sum(rs) / len(rs)
        p_new = p_ko + (1 - p_ko) * LOCK_FOE_SWITCH
        return p_new * r_bench + (1 - p_new) * r_cur

    def _lock_cost(self, view: BattleView, i: int, o: Option, data: dict, mega: bool, act: float) -> float:
        """The charge on a move option of a Choice holder (choice_lock): next turn's lock regret, capped at LOCK_EXIT."""
        if o.move in LOCK_FREE or (data.get("selfSwitch") and any(b.calc.cur_hp > 0 for b in view.my_bench)):
            return 0.0      # the item goes, or the user leaves the field: no lock
        p_ko = max((p for _, p in o.dmg.values()), default=0.0)
        return act * min(LOCK_EXIT, self._lock_regret(view, i, o.move, mega, p_ko))

    def _move_option(self, battle, view: BattleView, i: int, move: str, target: int, mega: bool,
                     threats, probs, weights) -> Option:
        me = view.me[i]
        data = self.dex.moves.get(move, {"category": "Status", "target": "self", "priority": 0, "id": move,
                                         "type": "???"})
        o = Option(i, None, "move", move=move, mega=mega)  # type: ignore[arg-type]
        mc = me.as_calc(mega)
        prio = data.get("priority", 0)
        danger = self._danger(view, threats, probs, i, prio, mega)
        act = 1 - danger
        acc = acc_base = _accuracy(data, mc, view)
        doubles = view.dex.format.doubles

        # ---- damage
        if data["category"] != "Status":
            tgt_kind = data["target"]
            ally_targeted = doubles and target in (-1, -2)
            if tgt_kind in SPREAD_FOES | SPREAD_ALL:
                foe_slots = [j for j, f in enumerate(view.opp) if f]
            elif doubles and target in (1, 2):
                foe_slots = [target - 1] if view.opp[target - 1] else []
            elif ally_targeted:
                foe_slots = []
            else:
                foe_slots = [j for j, f in enumerate(view.opp) if f][:1]
            n_targets = len(foe_slots) + (1 if tgt_kind in SPREAD_ALL and self._ally(view, i) else 0)
            spread = doubles and n_targets > 1
            def hit(j: int, foe: MonView, spread_flag: bool):
                """(E[frac], P(KO), helping-hand variant, p_prot, recoil) of this move into foe slot j."""
                side_abilities = [f.calc.ability for f in view.opp if f]
                if priority_blocked(data, mc, foe.calc, side_abilities, view.field_against(foe)):
                    return None
                res = view.dmg(me, foe, move, atk_mega=mega, dfn_mega=bool(foe.mega_calc), spread=spread_flag)
                popped = bool(res.rolls) and res.disguised
                if popped:      # intact Disguise: this hit only pops it (1/8 HP); extra hits of a multi-hit move land
                    bres = view.dmg(me, foe.busted(), move, atk_mega=mega, dfn_mega=False, spread=spread_flag)
                    n = res.expected_hits if res.expected_hits > 1 else 1.0
                    extra = (bres.mean * (n - 1) / n) if (bres.rolls and n > 1) else 0.0
                    res = DamageResult([max(1, round(foe.calc.max_hp * DISGUISE_CHIP)) + extra], res.move_type, 1, 1.0)
                if not res.rolls:
                    return None
                hp = max(foe.as_calc(bool(foe.mega_calc)).cur_hp, 1)
                p_prot = FOE_PROTECT_P if (_has_protect(foe) and foe.poke.protect_counter == 0
                                           and not foe.calc.invuln) else 0.0     # mid two-turn move: it can't Protect
                acc = 1.0 if foe.calc.glaive_rush else acc_base                 # Glaive Rush: moves always hit its user
                if move == "feint":
                    o.misc += FEINT_BREAK * p_prot * weights.get(j, 0.5)   # goes through and lifts Protect
                    p_prot = 0.0
                if move in ("suckerpunch", "thunderclap"):
                    p_prot = 1 - (1 - p_prot) * FOE_ATTACKS_P
                exp = min(1.0, res.mean / hp) * acc * act * (1 - p_prot)
                pko = res.ko_chance(hp) * acc * act * (1 - p_prot)
                if popped:
                    exp += DISGUISE_POP * acc * act * (1 - p_prot)
                    pko = 0.0
                q = view.illusion_q(j)
                if q > 0:       # the displayed foe may really be an unrevealed Zoroark
                    zoro = view.illusion_view(j)
                    zres = view.dmg(me, zoro, move, atk_mega=mega, dfn_mega=False, spread=spread_flag)
                    if zres.rolls and not zres.disguised:
                        zhp = max(zoro.calc.cur_hp, 1)
                        exp = (1 - q) * exp + q * min(1.0, zres.mean / zhp) * acc * act * (1 - p_prot)
                        pko = (1 - q) * pko + q * zres.ko_chance(zhp) * acc * act * (1 - p_prot)
                    else:
                        exp, pko = (1 - q) * exp, (1 - q) * pko
                hh = None
                ally_hh = self._ally(view, i)
                if ally_hh and "helpinghand" in ally_hh.moves:
                    hhr = view.dmg(me, foe, move, atk_mega=mega, dfn_mega=bool(foe.mega_calc), spread=spread_flag,
                                   helping=True)
                    if hhr.rolls and not hhr.disguised:
                        hh = (min(1.0, hhr.mean / hp) * acc * act * (1 - p_prot),
                              hhr.ko_chance(hp) * acc * act * (1 - p_prot))
                hits = data.get("multihit")
                n_hits = (sum(hits) / 2 if isinstance(hits, list) else hits) if hits else 1
                if parental_bond_applies(data, mc.ability, spread_flag):
                    n_hits = 2          # Parental Bond: two contact hits
                recoil = rules.contact_recoil(data, mc, foe.as_calc(bool(foe.mega_calc))) * n_hits
                return exp, pko, hh, p_prot, recoil

            for j in foe_slots:
                foe = view.opp[j]
                h = hit(j, foe, spread)
                if h is None:
                    continue
                exp, pko, hh, p_prot, recoil = h
                redirect = rules.redirect_split(data, mc, view.opp, j) if (doubles and not spread
                                                                            and tgt_kind in SINGLE_TARGET) else None
                if redirect:    # Follow Me / Rage Powder may pull this single-target move onto the foe's partner
                    r, pr = redirect
                    h_r = hit(r, view.opp[r], False)
                    o.dmg[j] = ((1 - pr) * exp, (1 - pr) * pko)
                    if h_r is not None:
                        old = o.dmg.get(r, (0.0, 0.0))
                        o.dmg[r] = (old[0] + pr * h_r[0], old[1] + pr * h_r[1])
                else:
                    o.dmg[j] = (exp, pko)
                if move == "fellstinger":
                    o.misc += FELL_STINGER_KO * pko
                if hh is not None:
                    o.hh_dmg[j] = hh
                if recoil:      # Rocky Helmet / Rough Skin / Iron Barbs: the user loses HP for every contact hit
                    cost = recoil * acc * act * (1 - p_prot)
                    if recoil * mc.max_hp >= mc.cur_hp:
                        cost += 0.5 * acc * act
                    o.misc -= cost
            ally = self._ally(view, i)
            if (tgt_kind in SPREAD_ALL or ally_targeted) and ally:
                res = view.dmg(me, ally, move, atk_mega=mega, spread=spread)
                if res.rolls and not res.disguised:
                    o.ally_dmg = min(1.0, res.mean / max(ally.calc.cur_hp, 1)) * 1.2 + KO_BONUS * res.ko_chance(ally.calc.cur_hp)
            if move in SEMI_INVULNERABLE and not mc.invuln and mc.item != "powerherb":
                self._charge_turn(view, o, i, mega, threats, probs, act)
            if move == "glaiverush":
                now, later = self._glaive_cost(view, i, mega, threats, probs, act)
                o.misc -= now + later
                o.sim_dup -= now
            o.misc += self._damaging_extras(view, i, data, [j for j in foe_slots if j in o.dmg], mega, act,
                                            weights, battle)
            if mc.ability == "contrary":
                o.sim_dup += self_drop_value(me, data, act)   # the search applies a Contrary user's stat change itself
            if move == "beatup" and ally_targeted and ally is not None and self.beatup_combo:
                o.misc += self._beatup_ally_value(view, i, ally, weights, act)
                o.beatup_ally = ally.calc.ability == "justified"
        else:
            o.misc += self._status_value(battle, view, i, data, target, mega, threats, probs, weights, danger)
            if self.ally_cost and doubles and move == "partingshot" and target in (-1, -2) and self._ally(view, i):
                o.misc -= PARTING_FOE_SHARE                       # the foe isn't the one that gets lowered
                o.ally_drop = self._ally_drop_cost(view, i, self._ally(view, i), threats, probs)
            o.protects = bool(data.get("stallingMove"))
            if o.protects:
                succ = (1 / 3) ** me.poke.protect_counter
                o.blocks = {j: succ * probs.get((j, i), 0) * (t[0] + KO_BONUS * t[1])
                            for (j, ii), t in threats.items() if ii == i}
            if move in REDIRECT and self._ally(view, i):
                o.redirect_move = move
            o.helping = move == "helpinghand" and self._ally(view, i) is not None
            o.setup = move in SETUP_VALUE
            if o.setup and self._setup_seen:
                o.setup_raw, o.setup_got = self._setup_seen
            if move in ("tailwind", "trickroom") and o.misc > 0.1:
                o.speed_setter = o.setup = True
            self._setup_seen = None

        if self._choice_lock_on() and mc.item in CHOICE_ITEMS:
            o.misc -= self._lock_cost(view, i, o, data, mega, act)

        # ---- Mega Evolution
        if mega:
            o.misc += self._mega_bonus(battle, view, i, threats, probs)
        return o

    def _beatup_ally_value(self, view: BattleView, i: int, ally: MonView, weights, act: float) -> float:
        """Beat Up aimed at a Justified partner: one Dark hit per healthy party member, each hit +1 Attack for the partner.

        Worth the partner's extra damage (its best physical attack, boosted, against each foe, capped at a KO) on this turn if
        it moves after the user and on the following turns, minus the user's lost action and the hits the partner takes."""
        if ally.calc.ability != "justified" or me_is_dead(ally):
            return 0.0
        mine = [m for m in view.me if m] + [b for b in view.my_bench if b]
        hits = sum(1 for m in mine if m.hp_frac > 0 and not getattr(m.poke, "status", None))
        stage = ally.calc.boosts.get("atk", 0)
        n = min(hits, 6 - stage)
        if n <= 0:
            return 0.0
        def stage_mult(k: int) -> float:
            return (2 + k) / 2 if k >= 0 else 2 / (2 - k)
        mult, cur_mult = stage_mult(stage + n), stage_mult(stage)
        foes = [(j, f) for j, f in enumerate(view.opp) if f]
        if not foes:
            return 0.0
        gain = 0.0
        for j, f in foes:
            best = 0.0
            for mv in ally.moves:
                d = self.dex.moves.get(mv)
                if not d or d["category"] != "Physical":
                    continue
                r = view.dmg(ally, f, mv, dfn_mega=bool(f.mega_calc),
                             spread=self.dex.format.doubles and d["target"] in SPREAD_FOES | SPREAD_ALL)
                if r.rolls and not r.disguised:
                    best = max(best, r.mean * _accuracy(d, ally.calc, view) / max(f.calc.cur_hp, 1))
            gain += weights.get(j, 0.5) * (min(1.0, best * mult / cur_mult) - min(1.0, best))
        gain /= max(len(foes), 1)
        p_first = view.moves_first(view.me[i], ally)
        this_turn, later = p_first * gain, BEATUP_PERSIST * gain
        return act * (this_turn + later) - BEATUP_HIT_COST * hits

    def _after_me(self, view: BattleView, i: int, mega: bool, threats, probs) -> tuple[float, float]:
        """(expected damage share of HP from foes that act after slot i this turn, all incoming), from the threat table."""
        me = view.me[i]
        after = total = 0.0
        for j, foe in enumerate(view.opp):
            if not foe:
                continue
            frac, _, prio, _ = threats.get((j, i), (0, 0, 0, False))
            x = probs.get((j, i), 0) * frac
            total += x
            after += x * (1 - view.moves_first(foe, me, prio, 0, a_mega=bool(foe.mega_calc), b_mega=mega))
        return after, total

    def _charge_turn(self, view: BattleView, o: Option, i: int, mega: bool, threats, probs, act: float) -> None:
        """Phantom Force / Fly / Dig / Dive on their charge turn: the damage lands next turn (discounted), and the user is
        out of reach of the foes that move after it this turn."""
        o.dmg = {j: (e * TWO_TURN_DELAY, k * TWO_TURN_DELAY) for j, (e, k) in o.dmg.items()}
        o.hh_dmg = {j: (e * TWO_TURN_DELAY, k * TWO_TURN_DELAY) for j, (e, k) in o.hh_dmg.items()}
        after, _ = self._after_me(view, i, mega, threats, probs)
        dodge = TWO_TURN_DODGE * min(after, view.me[i].hp_frac) * act
        o.misc += dodge
        o.sim_dup += dodge

    def _glaive_cost(self, view: BattleView, i: int, mega: bool, threats, probs, act: float) -> tuple[float, float]:
        """Glaive Rush doubles the damage its user takes until it next moves: the foes acting after it this turn, then
        (GLAIVE_NEXT of) next turn's incoming. Returns (this turn's part, next turn's part) in HP fractions."""
        after, total = self._after_me(view, i, mega, threats, probs)
        hp = view.me[i].hp_frac
        now = min(after, hp) * act
        later = GLAIVE_NEXT * min(total, max(0.0, hp - after)) * act
        return now, later

    def _ally(self, view: BattleView, i: int) -> MonView | None:
        if len(view.me) < 2:
            return None
        return view.me[1 - i]

    def _damaging_extras(self, view, i, data, foe_slots, mega, act, weights, battle) -> float:
        me = view.me[i]
        v = 0.0
        mid = data["id"]
        if mid in hazards.REMOVERS and not self.dex.format.doubles and self.hazard_model:   # Rapid Spin / Mortal Spin clear our side's hazards
            v += hazards.removal_value(self.dex, view, self.dex.format.picked_team_size) * act
        if mid == "fakeout":
            if not me.poke.first_turn:
                return -2.0       # fails
            if not foe_slots:
                return -0.5       # immune / blocked: a wasted turn
            for j in foe_slots:
                foe = view.opp[j]
                if foe.calc.ability in ("innerfocus", "shielddust") or foe.calc.item == "covertcloak":
                    continue
                v += 0.8 * weights.get(j, 0.5)
        sec = data.get("secondary") or {}
        sec_boosts = sec.get("boosts") or {}
        if sec.get("chance") == 100 and sec_boosts.get("spe", 0) < 0:
            v += rules.speed_drop_value(view.trick_room, len(foe_slots), act)
        if sec.get("chance") == 100 and (sec_boosts.get("spa", 0) < 0 or sec_boosts.get("atk", 0) < 0):
            v += 0.06 * len(foe_slots) * act
        if data.get("recoil"):
            v -= 0.08
        v += self_drop_value(me, data, act)
        if data.get("selfSwitch") and any(b.calc.cur_hp > 0 for b in view.my_bench):     # a pivot needs someone to pivot to
            v += 0.05
        if me.calc.item == "lifeorb":
            v -= 0.03
        if data.get("drain"):
            v += 0.05
        return v

    def _status_value(self, battle, view: BattleView, i, data, target, mega, threats, probs, weights,
                      danger) -> float:
        me = view.me[i]
        mid = data["id"]
        ally = self._ally(view, i)
        incoming = self._incoming(threats, probs, i)
        if data.get("stallingMove"):
            succ = (1 / 3) ** me.poke.protect_counter
            return (succ * (incoming + KO_BONUS * danger) * self.protect_factor - PROTECT_COST
                    + rules.low_hp_protect(me.hp_frac, danger, succ) + self._stall_value(view, i, succ))
        if mid == "perishsong":
            return self._perish_song_value(view, i, mega)
        if not self.dex.format.doubles:
            if mid in hazards.SETTERS:
                if not self.hazard_model:
                    return 0.0
                return hazards.setter_value(view, mid, self.dex.format.picked_team_size) * (1 - danger)
            if mid in hazards.REMOVERS:
                if not self.hazard_model:
                    return 0.0
                return hazards.removal_value(self.dex, view, self.dex.format.picked_team_size) * (1 - danger)
        if mid == "wideguard":
            spread_threat = sum(t[0] for (j, ii), t in threats.items() if t[3])
            return 0.6 * spread_threat - 0.05
        if mid == "quickguard":
            return 0.2 if any(f and "fakeout" in f.moves and f.poke.first_turn for f in view.opp) else 0.0
        if mid in REDIRECT or mid == "helpinghand":
            return 0.0 if ally else -0.5     # valued in the joint evaluation (see _move_option)
        if mid == "tailwind":
            if view.tailwind(True):
                return -0.3
            return self._speed_control_value(view, tailwind=True)
        if mid == "trickroom":
            return self._speed_control_value(view, trick_room=True)
        if mid in ("reflect", "lightscreen", "auroraveil"):
            sc = view.field_against(me).defender_screens
            if mid in sc or "auroraveil" in sc:
                return -0.2
            if mid == "auroraveil" and view.weather != "snowscape":
                return -0.5
            return self._screen_value(view, mid, threats, probs)
        if mid in SETUP_VALUE:
            stat = next(iter((data.get("boosts") or {"atk": 1})))
            if me.calc.boosts.get(stat, 0) >= 2:
                return 0.0
            raw = SETUP_VALUE[mid]
            got = raw * (1 - danger) * max(0.0, 1 - incoming)
            self._setup_seen = (raw, got)
            return got
        if mid in HEAL_FRAC:
            missing = 1 - me.calc.cur_hp / max(me.calc.max_hp, 1)
            v = min(missing, HEAL_FRAC[mid]) * 0.8 * (1 - danger)
            if mid in ("lifedew", "junglehealing", "lunarblessing") and ally:
                v += min(1 - ally.calc.cur_hp / max(ally.calc.max_hp, 1), HEAL_FRAC[mid]) * 0.8
            return v
        if mid == "healpulse" and ally and target in (-1, -2):
            return min(1 - ally.calc.cur_hp / max(ally.calc.max_hp, 1), 0.5) * 0.8
        foe = view.opp[target - 1] if target in (1, 2) and view.opp[target - 1] else \
            next((f for f in view.opp if f), None)
        if foe is None:
            return 0.0
        j = foe.slot if foe.slot is not None else 0
        side_abilities = [f.calc.ability for f in view.opp if f]
        if priority_blocked(data, me.as_calc(mega), foe.calc, side_abilities, view.field_against(foe)):
            return -0.2
        acc = _accuracy(data, me.as_calc(mega), view)
        st = data.get("status")
        if st or mid == "yawn":
            if foe.calc.status or _status_immune(view, foe, st or "slp", data):
                return -0.2
            if st == "slp":
                return 0.55 * acc * weights.get(j, 0.5)
            if mid == "yawn":
                return 0.2 * weights.get(j, 0.5)
            if st == "brn":
                phys = sum(1 for m in foe.moves if self.dex.moves.get(m, {}).get("category") == "Physical")
                return 0.35 * acc * (phys / max(len(foe.moves), 1)) * weights.get(j, 0.5)
            if st == "par":
                return 0.3 * acc * (1.0 if foe.spe > me.spe else 0.4)
            return 0.12 * acc
        if mid == "taunt":
            setup = sum(1 for m in foe.moves if self.dex.moves.get(m, {}).get("category") == "Status")
            return 0.08 * setup
        if self.ally_cost and target in (-1, -2) and ally and mid != "partingshot" and mid not in ALLY_STATUS_OK:
            return -1.0              # a real sleep / paralysis / drop on our own partner (the options are normally filtered out already)
        if mid in ("partingshot",):
            return 0.25
        if mid == "encore":
            return 0.05
        boosts = data.get("boosts") or {}
        if data["target"] in SINGLE_TARGET | SPREAD_FOES and boosts and all(x < 0 for x in boosts.values()):
            if view.trick_room and boosts.get("spe", 0) < 0:
                return rules.speed_drop_value(True, 1, acc)      # a slower foe moves first under Trick Room
            return 0.1 * acc
        return 0.01

    # ---- archetype play (general heuristics, shared by both sides) ---------------------------------
    def _trappers(self, view: BattleView, i: int, mega: bool) -> list[tuple[str, tuple[str, ...]]]:
        out = []
        for k, m in enumerate(view.me):
            if m:
                out.append((m.as_calc(mega and k == i).ability, m.moves))
        return out

    def _foe_trap(self, view: BattleView, foe: MonView, trappers) -> float:
        return 1.0 if is_trapped(foe.poke) else rules.trap_chance(trappers, foe.as_calc(bool(foe.mega_calc)))

    def _perish_song_value(self, view: BattleView, i: int, mega: bool) -> float:
        trappers = self._trappers(view, i, mega)
        foes = [f for f in view.opp if f]
        trap = [self._foe_trap(view, f, trappers) for f in foes]
        already = [perish_counter(f.poke) is not None for f in foes]
        can_leave = bool(view.my_bench)
        return rules.perish_song_value(trap, already, sum(1 for m in view.me if m), can_leave)

    def _stall_value(self, view: BattleView, i: int, succ: float) -> float:
        """Extra Protect value when waiting is the plan: trapped foes counting down, or a hostile speed field."""
        trappers = self._trappers(view, i, False)
        foes = [f for f in view.opp if f]
        v = rules.perish_stall_value([perish_counter(f.poke) for f in foes],
                                     [self._foe_trap(view, f, trappers) for f in foes], succ)
        mine = [m.spe for m in view.me if m]
        theirs = [f.spe for f in foes]
        if mine and theirs:
            avg_m, avg_f = sum(mine) / len(mine), sum(theirs) / len(theirs)
            if view.trick_room:
                v += rules.hostile_field_stall(avg_m > avg_f, view.field_turns_left("trickroom"), succ)
            elif view.tailwind(False) and not view.tailwind(True):
                v += rules.hostile_field_stall(avg_m < avg_f, view.field_turns_left("tailwind"), succ)
        return v

    def _screen_value(self, view: BattleView, mid: str, threats, probs) -> float:
        incoming = sum(self._incoming(threats, probs, i) for i, m in enumerate(view.me) if m)
        share = 1.0
        if mid != "auroraveil":
            cat = "Physical" if mid == "reflect" else "Special"
            moves = [self.dex.moves.get(m, {}) for f in view.opp if f for m in f.moves]
            dmg = [d for d in moves if d.get("category") in ("Physical", "Special")]
            share = (sum(1 for d in dmg if d["category"] == cat) / len(dmg)) if dmg else 0.5
        return rules.screens_value(incoming, share)

    def _priority_cover(self, view: BattleView, i: int, cand: MonView, probs) -> float:
        """Value of switching in a Pokemon whose side blocks the priority moves (Fake Out, Extreme Speed, ...)
        aimed at either of our slots: Queenly Majesty / Armor Tail / Dazzling protect the whole side, and Psychic
        Terrain blocks grounded targets. Switching *before* the hit means the Fake Out is blocked rather than landing
        and flinching, and the switch-in also covers the partner the foe is more likely to target."""
        total = 0.0
        partner = view.me[1 - i] if len(view.me) > 1 else None
        for k, target in enumerate(view.me):
            if target is None:
                continue
            if k == i:
                new_def, new_ab = cand, [cand.calc.ability] + ([partner.calc.ability] if partner else [])
            else:
                new_def, new_ab = target, [cand.calc.ability, target.calc.ability]
            old_ab = [m.calc.ability for m in view.me if m]
            for j, foe in enumerate(view.opp):
                if not foe:
                    continue
                p = probs.get((j, k), 0.0)
                if p <= 0:
                    continue
                fc = foe.as_calc(bool(foe.mega_calc))
                best = 0.0
                for mv in foe.moves:
                    data = self.dex.moves.get(mv)
                    if not data or data.get("priority", 0) <= 0 or (mv == "fakeout" and not foe.poke.first_turn):
                        continue
                    if not priority_blocked(data, fc, new_def.calc, new_ab, view.field_against(new_def)):
                        continue
                    if priority_blocked(data, fc, target.calc, old_ab, view.field_against(target)):
                        continue
                    gain = 0.8 if mv == "fakeout" else 0.0                  # the flinch that would cost our move
                    if data["category"] != "Status":
                        res = view.dmg(foe, target, mv, atk_mega=bool(foe.mega_calc))
                        if res.rolls and not res.disguised:
                            hp = max(target.calc.cur_hp, 1)
                            gain += min(1.0, res.mean / hp) + KO_BONUS * res.ko_chance(hp)
                    best = max(best, gain)
                total += p * FOE_ATTACKS_P * best
        return total

    def _perish_switch_bonus(self, view: BattleView, i: int) -> float:
        cur = view.me[i]
        mine = perish_counter(cur.poke)
        expiring = sum(1 for m in view.me if m and perish_counter(m.poke) is not None and perish_counter(m.poke) <= 1)
        trappers = self._trappers(view, i, False)
        foes_exp = sum(1 for f in view.opp if f and (perish_counter(f.poke) or 9) <= 1
                       and self._foe_trap(view, f, trappers) >= 0.99)
        return rules.perish_leave_value(mine, expiring, foes_exp)

    def _speed_control_value(self, view: BattleView, *, tailwind: bool = False, trick_room: bool = False) -> float:
        mine = [m for m in view.me + view.my_bench if m]
        foes = [f for f in view.opp if f] + view.opp_bench[:2]
        gain = 0
        for m in mine:
            for f in foes:
                now = view.moves_first(m, f)
                if tailwind:
                    after = 1.0 if (m.spe * 2 > f.spe) != view.trick_room else 0.0
                else:
                    faster = m.spe > f.spe
                    after = 1.0 if (faster if view.trick_room else not faster) else 0.0
                gain += after - now
        scale = 0.6 / max(len(mine), 1)
        return gain * scale - 0.05

    def _mega_bonus(self, battle, view: BattleView, i: int, threats=None, probs=None) -> float:
        """Only the Mega designated at team preview Mega Evolves while it can still do so.

        "always" (default): a flat bonus, so the designated Mega evolves on its first chance. "timed": evolving now is worth
        the form's real lasting gain (this board's offence and defence advantage over MEGA_HORIZON turns) times the chance
        that waiting loses it (the holder is KO'd this turn), plus a small tempo pull and the flinch a Fake Out would cost
        when only the current ability blocks it (Inner Focus Dragonite). The turn's own gain or loss from the form (damage
        dealt, speed, the type and ability it takes on) is already in the option's damage and in the search's simulation."""
        me = view.me[i]
        info = self.preview.get(battle.battle_tag)
        if not info or not info.designated:
            return MEGA_BASE
        mine = to_id(me.set.species)
        fixed = None
        if mine == info.designated:
            fixed = MEGA_BASE + 0.2
        else:
            alive = {to_id(v.set.species) for v in view.me + view.my_bench if v and v.mega_calc}
            if info.designated in alive:
                return -HOLD_PENALTY
            # the designated Mega is gone: the best remaining one takes over
            best = max(alive, key=lambda sp: info.mega_value.get(sp, 0.0), default=mine)
            if best != mine:
                return -HOLD_PENALTY
            fixed = MEGA_BASE
        if self.mega_compare:
            self._cmp_ok = True                 # the designated Mega is a real candidate: priced by the search, not by a bonus
            return 0.0
        if self.mega_timing != "timed" or threats is None:
            return fixed
        adv = self._mega_advantage(view, i)
        lasting = MEGA_HORIZON * max(MEGA_ADV_FLOOR, adv)
        p_lost = 1.0
        for (j, ii), t in threats.items():
            if ii == i:
                p_lost *= 1 - probs.get((j, i), 0) * t[1]
        p_lost = 1 - p_lost
        flinch = self._flinch_swing(view, i, probs)
        bonus = MEGA_TEMPO + lasting * p_lost + flinch
        self._mega_seen[i] = (round(adv, 3), round(p_lost, 3), round(flinch, 3), round(bonus, 3))
        return bonus

    def _mega_advantage(self, view: BattleView, i: int) -> float:
        """Per-turn gain of this Pokemon's Mega form against the foes on the field: damage dealt up, damage taken down."""
        me = view.me[i]
        foes = [f for f in view.opp if f]
        if not foes or me is None or me.mega_calc is None:
            return 0.0
        gain = 0.0
        for f in foes:
            fm = bool(f.mega_calc)
            gain += (self._best_frac(view, me, f, mega=True, foe_mega=fm) - self._best_frac(view, me, f, mega=False, foe_mega=fm)) / 2
            gain += (self._best_frac(view, f, me, mega=fm, foe_mega=False) - self._best_frac(view, f, me, mega=fm, foe_mega=True)) / 2
            if me.mega_spe > f.spe >= me.spe:
                gain += 0.1                      # the form outspeeds a foe the current one does not
        return gain / len(foes)

    def _flinch_swing(self, view: BattleView, i: int, probs) -> float:
        """Value of the Fake Out flinch the evolution avoids (+) or walks into (-), by which form's ability blocks it."""
        me = view.me[i]
        block = ("innerfocus", "shielddust")
        if me is None or me.mega_calc is None:
            return 0.0
        now = me.calc.ability in block or me.calc.item == "covertcloak"
        then = me.mega_calc.ability in block or me.calc.item == "covertcloak"
        if now == then:
            return 0.0
        p = 0.0
        for j, f in enumerate(view.opp):
            if f and "fakeout" in f.moves and f.poke.first_turn and "Ghost" not in me.calc.types:
                p = max(p, probs.get((j, i), 0.5) if probs else 0.5)
        return FLINCH_COST * p * (1 if then else -1)

    def _switch_value(self, view: BattleView, threats, probs, i: int, sw, forced: bool = False,
                      locked: str | None = None) -> float:
        cand = next((b for b in view.my_bench if b.poke is sw), None)
        if cand is None:
            return -1.0
        foes = [f for f in view.opp if f]
        off_new = max((self._best_frac(view, cand, f, mega=False, foe_mega=bool(f.mega_calc)) for f in foes),
                      default=0.0)
        in_new = sum(self._best_frac(view, f, cand, mega=bool(f.mega_calc), foe_mega=False) for f in foes) / max(len(foes), 1)
        hz = 0.0 if self.dex.format.doubles or not self.hazard_model else hazards.entry_cost(self.dex, view, cand, True)
        if forced:
            return off_new - 0.8 * in_new + 0.1 * (cand.spe > max((f.spe for f in foes), default=0)) - hz
        cur = view.me[i]
        off_cur = max((self._best_frac(view, cur, f, mega=False, foe_mega=bool(f.mega_calc),
                                       moves=(locked,) if locked else None) for f in foes), default=0.0)
        in_cur = self._incoming(threats, probs, i)
        # the foes aiming at this slot would hit the switch-in instead: use *their* predicted damage into it
        my_abilities = [m.calc.ability for m in view.me if m]
        in_pred = 0.0
        for j, foe in enumerate(view.opp):
            if foe:
                t = self._best_threat(view, foe, cand, my_abilities, bool(foe.mega_calc))
                in_pred += probs.get((j, i), 0) * (t[0] + KO_BONUS * t[1])
        return ((in_cur - in_pred) + 0.5 * (off_new - off_cur) - self.switch_cost - hz
                + self._perish_switch_bonus(view, i) + self._priority_cover(view, i, cand, probs))

    # ==================================================================== choosing
    def _joint_value(self, a: Option, b: Option, weights: dict[int, float], view: BattleView) -> float:
        if a.mega and b.mega:
            return float("-inf")
        if a.kind == "switch" and b.kind == "switch" and a.switch_to is b.switch_to:
            return float("-inf")
        v = a.misc + b.misc
        for bu, other in ((a, b), (b, a)):      # the partner's Protect blocks the Beat Up hits: no boost, the turn is wasted
            if bu.beatup_ally and other.protects:
                v -= bu.misc + 0.3
        dmg_a, dmg_b = a.dmg, b.dmg
        for helper, other in ((a, b), (b, a)):
            if not helper.helping:
                continue
            if not other.dmg:
                v -= 0.2
                continue
            gain = max((other.hh_dmg.get(j, (0, 0))[1] - pk for j, (_, pk) in other.dmg.items()), default=0.0)
            if gain >= HH_KO_GAIN or self._no_attack.get(helper.slot, False):
                boosted = {j: other.hh_dmg.get(j, d) for j, d in other.dmg.items()}
                if other is b:
                    dmg_b = boosted
                else:
                    dmg_a = boosted
            else:
                v -= 0.15    # the boost doesn't change a KO and we have a real attack
        for red, other in ((a, b), (b, a)):
            if red.redirect_move and other.kind in ("move", "switch") and not other.protects:
                partner_ko, threat_p, self_ko = self._redir.get((red.slot, red.redirect_move), (0, 0, 1))
                if (partner_ko >= REDIRECT_KO or other.setup) and self_ko < REDIRECT_SELF_KO:
                    v += 0.8 * threat_p + (0.3 if other.setup else 0.0) + rules.setup_cover_bonus(
                        other.setup_raw, other.setup_got)
                else:
                    v -= 0.15
        for setter, other in ((a, b), (b, a)):
            if setter.speed_setter and other.move == "fakeout" and other.dmg:
                v += rules.SETTER_COVER_FAKE_OUT      # Fake Out keeps the setter safe while it sets
        for j in set(dmg_a) | set(dmg_b):
            ea, pa = dmg_a.get(j, (0.0, 0.0))
            eb, pb = dmg_b.get(j, (0.0, 0.0))
            p = 1 - (1 - pa) * (1 - pb)
            p = max(p, min(1.0, max(0.0, (ea + eb - 0.85) / 0.3)) * 0.8)
            v += weights.get(j, 0.5) * (min(1.0, ea + eb) + KO_BONUS * p)
        for hitter, partner in ((a, b), (b, a)):
            if hitter.ally_drop is not None:
                v -= self._ally_drop_joint(hitter, partner, weights)
        if not b.protects:
            v -= a.ally_dmg
        if not a.protects:
            v -= b.ally_dmg
        for p_opt, other in ((a, b), (b, a)):
            if p_opt.blocks:
                odmg = dmg_a if other is a else dmg_b
                v += PROTECT_TEMPO * sum(blk * odmg.get(j, (0.0, 0.0))[1] for j, blk in p_opt.blocks.items())
        return v

    def _joint_scored(self, battle, view: BattleView):
        """Every joint action of the two slots, scored: (scored, per_slot, weights, threats, probs)."""
        threats = self._threats(view)
        probs = self._target_probs(view, threats)
        weights = {j: self._foe_weight(view, threats, probs, j) for j, f in enumerate(view.opp) if f}
        per_slot = []
        for i in range(2):
            if any(battle.force_switch) and not battle.force_switch[i]:
                per_slot.append([Option(i, PassBattleOrder(), "pass")])
                continue
            opts = self._options(battle, view, i, threats, probs, weights)
            per_slot.append(opts or [Option(i, PassBattleOrder(), "pass")])
        self._no_attack = {i: max((o.misc + sum(e + KO_BONUS * p for e, p in o.dmg.values())
                                   for o in opts if o.dmg and not o.mega), default=0.0) < NO_ATTACK
                           for i, opts in enumerate(per_slot)}
        self._redir = {(o.slot, o.redirect_move): self._redirect_ctx(view, threats, probs, o.slot, o.redirect_move)
                       for opts in per_slot for o in opts if o.redirect_move}
        scored = [(self._joint_value(a, b, weights, view), (a, b)) for a in per_slot[0] for b in per_slot[1]]
        scored = [x for x in scored if x[0] > float("-inf")]
        return scored, per_slot, weights, threats, probs

    def _drop_offence(self, view: BattleView, mon: MonView) -> dict[str, float]:
        """The best damage fraction per category that `mon` deals to the foes (what an Atk / SpA drop takes from)."""
        off = {"Physical": 0.0, "Special": 0.0}
        foes = [f for f in view.opp if f]
        for mv in mon.moves:
            data = self.dex.moves.get(mv)
            if not data or data["category"] == "Status" or not foes:
                continue
            frac = sum(min(1.0, view.dmg(mon, f, mv, atk_mega=False, dfn_mega=bool(f.mega_calc),
                                         spread=False).mean / max(f.as_calc(bool(f.mega_calc)).max_hp, 1)) for f in foes) / len(foes)
            off[data["category"]] = max(off[data["category"]], frac)
        return off

    def _drop_loss_per_turn(self, view: BattleView, mon: MonView, loss: dict[str, float]) -> float:
        off = self._drop_offence(view, mon)
        return max(off.values()) - max(off[c] * (1 - loss[c]) for c in off)

    def _ally_drop_cost(self, view: BattleView, i: int, ally: MonView, threats=None, probs=None) -> tuple:
        """What Parting Shot at the partner costs: (persistent cost, share of damage lost per category, user moves first, stay model).

        The partner takes -1 Atk and -1 SpA (an ability can bounce, block or reverse that). The drop lasts until its holder
        switches out, so the loss is the holder's offence (best damage fraction per category vs the foes) times the lost share, for
        the turns it is expected to stay: DROP_PERSIST in the plain model; with ally_stay, DROP_FUTURE x P(it survives this turn) x
        P(it does not leave later), and the joint evaluation decides who holds the drop (see _ally_drop_joint)."""
        drops = {"atk": -1, "spa": -1}
        ab = ally.calc.ability
        if ab in DROP_BLOCKED:
            return (0.0, {"Physical": 0.0, "Special": 0.0}, False, None)
        delta = {k: v + rules.stat_drop_reaction(ab, drops).get(k, 0) for k, v in drops.items()}
        if ab == "contrary":
            delta = {k: -v for k, v in delta.items()}
        mult = {k: ((2 + d) / 2 if d >= 0 else 2 / (2 - d)) for k, d in delta.items()}
        loss = {"Physical": 1 - mult["atk"], "Special": 1 - mult["spa"]}
        faster = (me_spe := view.me[i].spe) != ally.spe and ((me_spe > ally.spe) != bool(view.trick_room))
        if not self.ally_stay:
            return (DROP_PERSIST * self._drop_loss_per_turn(view, ally, loss), loss, faster, None)
        p_survive = 1.0
        if threats:
            for (j, ii), t in threats.items():
                if ii == 1 - i:
                    p_survive *= 1 - probs.get((j, ii), 0) * t[1]
        stay = DROP_FUTURE * p_survive * (1 - DROP_LEAVE_P)
        return (stay * self._drop_loss_per_turn(view, ally, loss), loss, faster, (stay, view))

    def _ally_drop_joint(self, hitter: Option, partner: Option, weights: dict[int, float]) -> float:
        persist, loss, faster, model = hitter.ally_drop
        if model is None:                               # plain model
            if partner.kind == "switch":
                return 0.0                              # (not what the game does: the switch-in takes the drop)
            now = 0.0
            if faster and partner.dmg and not partner.protects:
                cat = (self.dex.moves.get(partner.move) or {}).get("category")
                now = loss.get(cat, 0.0) * sum(weights.get(j, 0.5) * e for j, (e, _) in partner.dmg.items())
            return persist + now
        stay, view = model
        if partner.kind == "switch":
            # switches go first, so Parting Shot hits the Pokemon that comes in; it holds the drop for a fresh stay
            cand = next((b for b in view.my_bench if b.poke is partner.switch_to), None)
            if cand is None:
                return persist
            return stay * self._drop_loss_per_turn(view, cand, loss)
        now = 0.0
        if faster and partner.dmg and not partner.protects:
            cat = (self.dex.moves.get(partner.move) or {}).get("category")
            now = loss.get(cat, 0.0) * sum(weights.get(j, 0.5) * e for j, (e, _) in partner.dmg.items())
        if partner.kind == "move" and partner.move in PIVOT_MOVES and faster:
            return now                                  # takes the drop, then leaves: it resets, only this turn's damage is lost
        return persist + now

    def _choose_doubles(self, battle: DoubleBattle, view: BattleView) -> BattleOrder:
        scored, per_slot, weights, threats, probs = self._joint_scored(battle, view)
        if not scored:
            return DoubleBattleOrder(DefaultBattleOrder(), DefaultBattleOrder())
        best_v, best = self._pick(scored)
        a, b = best
        if self.trace is not None:
            self._record(battle, view, per_slot, best, best_v, weights, threats, probs)
        return DoubleBattleOrder(a.order, b.order)

    def _record(self, battle, view, per_slot, best, best_v, weights, threats=None, probs=None) -> None:
        def desc(o: Option) -> str:
            if o.kind == "move":
                t = o.order.move_target
                return f"{o.move}{'+mega' if o.mega else ''}{f'->{t}' if t else ''}"
            return o.kind + (f" {o.switch_to.species}" if o.switch_to is not None else "")
        me = [m.calc.species if m else "-" for m in view.me]
        foes = [f"{f.calc.species}({f.hp_frac:.0%})" if f else "-" for f in view.opp]
        self.trace.append(f"T{battle.turn} {me} vs {foes} -> {desc(best[0])} + {desc(best[1])} = {best_v:.2f}")
        for o, other in ((best[0], best[1]), (best[1], best[0])):
            if o.redirect_move:
                pk, th, sk = self._redir.get((o.slot, o.redirect_move), (0, 0, 0))
                self.trace.append(f"    why {o.redirect_move}: partner KO risk {pk:.2f}, partner setup {other.setup}, "
                                  f"self KO risk from unredirectable {sk:.2f}")
            if o.helping:
                gain = max((other.hh_dmg.get(j, (0, 0))[1] - pk for j, (_, pk) in other.dmg.items()), default=0.0)
                self.trace.append(f"    why helpinghand: partner KO gain {gain:+.2f}, user has no attack "
                                  f"{self._no_attack.get(o.slot)}")
        if threats is not None:
            for i, m in enumerate(view.me):
                if m:
                    self.trace.append(f"    slot{i} {m.calc.species} hp {m.hp_frac:.0%}: danger(prio 0) "
                                      f"{self._danger(view, threats, probs, i, 0, False):.2f}, incoming "
                                      f"{self._incoming(threats, probs, i):.2f}; threats " + ", ".join(
                                          f"foe{j}:{t[0]:.2f}/{t[1]:.2f}{'S' if t[3] else ''}"
                                          for (j, ii), t in sorted(threats.items()) if ii == i)
                                      + f"; speed {m.spe} vs " + ", ".join(
                                          f"{f.calc.species} {f.spe}({f.set.nature})" for f in view.opp if f))
        for i, opts in enumerate(per_slot):
            top = sorted(opts, key=lambda o: -(o.misc + sum(e + KO_BONUS * p for e, p in o.dmg.values())))[:4]
            self.trace.append(f"    slot{i}: " + ", ".join(
                f"{desc(o)} {o.misc + sum(e + KO_BONUS * p for e, p in o.dmg.values()):.2f}" for o in top))

    def _choose_singles(self, battle: AbstractBattle, view: BattleView) -> BattleOrder:
        threats = self._threats(view)
        probs = self._target_probs(view, threats)
        weights = {j: self._foe_weight(view, threats, probs, j) for j, f in enumerate(view.opp) if f}
        opts = self._options(battle, view, 0, threats, probs, weights)
        if not opts:
            return DefaultBattleOrder()
        empty = Option(0, PassBattleOrder(), "pass")
        self._no_attack, self._redir = {}, {}
        _, best = self._pick([(self._joint_value(o, empty, weights, view), o) for o in opts])
        return best.order

    def _pick(self, scored: list[tuple[float, object]]) -> tuple[float, object]:
        """Softmax over the top-K scored actions (temperature 0 = argmax)."""
        scored = sorted(scored, key=lambda x: -x[0])[:TOP_K]
        if self.temperature <= 0 or len(scored) == 1:
            return scored[0]
        import math
        top = scored[0][0]
        weights = [math.exp((v - top) / self.temperature) for v, _ in scored]
        return self.rng.choices(scored, weights=weights, k=1)[0]


# ---- helpers ---------------------------------------------------------------------------------------

def _accuracy(data: dict, mc, view: BattleView) -> float:
    acc = data.get("accuracy", True)
    if acc is True or mc.ability == "noguard":
        return 1.0
    if data["id"] in ("thunder", "hurricane") and view.weather == "raindance":
        return 1.0
    if data["id"] == "blizzard" and view.weather == "snowscape":
        return 1.0
    a = acc / 100
    if mc.ability == "compoundeyes":
        a *= 1.3
    if mc.ability == "hustle" and data["category"] == "Physical":
        a *= 0.8
    if mc.item == "widelens":
        a *= 1.1
    return min(1.0, a)


PROTECT_MOVES = {"protect", "detect", "spikyshield", "kingsshield", "banefulbunker", "silktrap", "burningbulwark"}


def self_drop_value(me: MonView, data: dict, act: float) -> float:
    """A damaging move that lowers its user's stats (Leaf Storm, Draco Meteor, Close Combat): a small cost, or for a
    Contrary user a gain per stage it rises (half a stage's worth past +2, none at +6)."""
    self_boosts = (data.get("self") or {}).get("boosts") or {}
    if not any(x < 0 for x in self_boosts.values()):
        return 0.0
    if me.calc.ability != "contrary":
        return -0.05
    gain = sum(-x * (0.5 if me.calc.boosts.get(k, 0) >= 2 else 1.0)
               for k, x in self_boosts.items() if x < 0 and me.calc.boosts.get(k, 0) < 6)
    return CONTRARY_STAGE * gain * act


def _has_protect(m: MonView) -> bool:
    return bool(PROTECT_MOVES & set(m.moves))


def _status_immune(view: BattleView, foe: MonView, st: str, data: dict) -> bool:
    c = foe.calc
    grounded = "Flying" not in c.types and c.ability != "levitate"
    if data.get("flags", {}).get("powder") and ("Grass" in c.types or c.ability == "overcoat"
                                                or c.item == "safetygoggles"):
        return True
    if c.ability == "goodasgold":
        return True
    if view.terrain == "mistyterrain" and grounded:
        return True
    if st == "slp":
        return c.ability in SLEEP_IMMUNE_ABILITIES or (view.terrain == "electricterrain" and grounded)
    if st == "brn":
        return "Fire" in c.types or c.ability in ("waterveil", "waterbubble", "thermalexchange")
    if st == "par":
        return "Electric" in c.types or (data["type"] == "Electric" and "Ground" in c.types) or c.ability == "limber"
    if st in ("psn", "tox"):
        return "Poison" in c.types or "Steel" in c.types or c.ability == "immunity"
    return False
