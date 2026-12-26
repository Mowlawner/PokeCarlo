"""Play battles between two teams on the local Showdown server via poke-env.

The decision-making policy is a separate object (`Policy`) so bots are swappable;
`PolicyPlayer` adapts any policy to poke-env's Player API. `MatchRunner` keeps one
logged-in pair of players and swaps teams between matchups, so many matchups can be
played without reconnecting.
"""

from __future__ import annotations

import asyncio
import collections
import hashlib
import json
import logging
import os
import random
from pathlib import Path
import time
from dataclasses import dataclass, field
from typing import Protocol

from poke_env import AccountConfiguration, LocalhostServerConfiguration, ServerConfiguration
from poke_env.battle import AbstractBattle
from poke_env.concurrency import POKE_LOOP, handle_threaded_coroutines
from poke_env.player import BattleOrder, Player

from . import names, showdown
from .calc import calc_rules
from .dex import Dex, to_id
from .teams import Team

log = logging.getLogger(__name__)


# --- policies ------------------------------------------------------------------

class Policy(Protocol):
    name: str

    def choose_move(self, battle: AbstractBattle) -> BattleOrder: ...

    def teampreview(self, battle: AbstractBattle, bring: int) -> str:
        """Return '/team 1234...' choosing `bring` mons (first ones lead). Use
        `preview_order`, which marks the selections as poke-env expects."""
        ...


def preview_order(battle: AbstractBattle, order: list[int]) -> str:
    """Build a teampreview command from 1-based slots, marking the selections."""
    mons = list(battle.team.values())
    for j, m in enumerate(mons, 1):
        m._selected_in_teampreview = j in order
    return "/team " + "".join(str(i) for i in order)


class RandomPolicy:
    """Uniform over legal joint actions; random bring/leads."""
    name = "random"

    def __init__(self, seed: int | None = None):
        self.rng = random.Random(seed)

    def choose_move(self, battle: AbstractBattle) -> BattleOrder:
        return Player.choose_random_move(battle)

    def teampreview(self, battle: AbstractBattle, bring: int) -> str:
        slots = list(range(1, len(battle.team) + 1))
        self.rng.shuffle(slots)
        return preview_order(battle, slots[:bring])


@dataclass
class PolicyContext:
    """What a policy may know about the format: its rules/data and the usage prior."""
    dex: Dex
    prior: object          # CandidatePool built from the stats source (opponent set guesses)


def _greedy(ctx: PolicyContext, seed: int | None = None):
    from .bot.greedy import GreedyPolicy
    return GreedyPolicy(ctx.dex, ctx.prior, seed=seed)


def _greedy_variant(**kw):
    def make(ctx: PolicyContext, seed: int | None = None):
        from .bot.greedy import GreedyPolicy
        return GreedyPolicy(ctx.dex, ctx.prior, seed=seed, **kw)
    return make


def _lab_variant(name, roles, **kw):
    def make(ctx: PolicyContext, seed: int | None = None):
        from .bot.lablineup import _make
        return _make(name, roles, **kw)(ctx, seed)
    return make


def _forced_variant(**kw):
    def make(ctx: PolicyContext, seed: int | None = None):
        from .bot.forced import ForcedSearch
        return ForcedSearch(ctx.dex, ctx.prior, seed=seed, depth=1, **kw)
    return make


def _search_variant(**kw):
    def make(ctx: PolicyContext, seed: int | None = None):
        from .bot.search import SearchPolicy
        return SearchPolicy(ctx.dex, ctx.prior, seed=seed, **kw)
    return make


def _simprev_variant(**kw):
    def make(ctx: PolicyContext, seed: int | None = None):
        from .bot.simpreview import SimPreview
        return SimPreview(ctx.dex, ctx.prior, seed=seed, depth=1, ally_cost=True, ally_stay=True, **kw)
    return make


def _mcts_variant(**kw):
    def make(ctx: PolicyContext, seed: int | None = None):
        from .bot.mcts import MCTSPolicy
        return MCTSPolicy(ctx.dex, ctx.prior, seed=seed, **kw)
    return make


POLICIES = {
    "random": lambda ctx, seed=None: RandomPolicy(seed),
    "greedy": _greedy,
    # opponent variants for robustness checks (does a team only beat the default bot's habits?)
    "greedy-argmax": _greedy_variant(temperature=0.0),
    "greedy-switchy": _greedy_variant(switch_cost=0.0),
    "greedy-protective": _greedy_variant(protect_factor=0.9),
    "greedy-noprotect": _greedy_variant(protect_factor=0.1),
    # closed sheets: use each foe's most likely set instead of sampling one per game
    "greedy-mode": _greedy_variant(belief="mode"),
    # the lead/bring scorer before the Intimidate / Fake Out / priority / redirection terms (for comparison)
    "greedy-oldlead": _greedy_variant(lead_aware=False),
    # brings, leads and the Mega scored against several plausible brings of the other side (worst quarter counts half)
    "greedy-rp": _greedy_variant(preview_mode="robust"),
    # default pilot for searches: partner-aware Parting Shot / stat drops plus timed Mega (matched or beat plain greedy within noise)
    "greedy-mt": _greedy_variant(ally_cost=True, ally_stay=True, mega_timing="timed"),
    # shallow search over joint actions (doubles; falls back to greedy elsewhere)
    "search": _search_variant(),
    "search-d1": _search_variant(depth=1),
    "mcts": _mcts_variant(),
    "mcts-fast": _mcts_variant(iterations=40, rollout_depth=3),
    "mcts-deep": _mcts_variant(iterations=400, rollout_depth=6),
    "mcts-closed": _mcts_variant(sample_sets=True),
    "mcts-search": _mcts_variant(rollout="search"),       # search-d1 rollouts: finds the Tsareena line, about 5x slower
    "search-d1-forced": _forced_variant(),
    "search-d1-allycost": _search_variant(depth=1, ally_cost=True),
    "search-d1-allystay": _search_variant(depth=1, ally_cost=True, ally_stay=True),
    # bring scorer speed modes (speed_scorer_protocol.md): explicit, so comparisons stay valid if a format's default changes
    "search-d1-allystay-ko": _search_variant(depth=1, ally_cost=True, ally_stay=True, preview_speed="ko"),
    "search-d1-allystay-flat": _search_variant(depth=1, ally_cost=True, ally_stay=True, preview_speed="flat"),
    # Choice-lock model on / off (choice_lock_protocol.md): explicit, so comparisons stay valid if a format's default changes
    "search-d1-allystay-choice": _search_variant(depth=1, ally_cost=True, ally_stay=True, choice_lock=True),
    "search-d1-allystay-nochoice": _search_variant(depth=1, ally_cost=True, ally_stay=True, choice_lock=False),
    # revenge-kill bring term on / off (revenge_scorer_protocol.md): explicit, so comparisons stay valid if a format's default changes
    "search-d1-allystay-revenge": _search_variant(depth=1, ally_cost=True, ally_stay=True, revenge=0.5),
    "search-d1-allystay-norevenge": _search_variant(depth=1, ally_cost=True, ally_stay=True, revenge=0.0),
    # singles-specific support weights (singles_support_protocol.md); opt-in, revenge term off
    "search-d1-allystay-sgsupport": _search_variant(depth=1, ally_cost=True, ally_stay=True, revenge=0.0, singles_support=True),
    "search-d1-mt": _search_variant(depth=1, ally_cost=True, ally_stay=True, mega_timing="timed"),
    "search-d1-megacmp": _search_variant(depth=1, ally_cost=True, ally_stay=True, mega_compare=True),   # Mega vs plain line compared by the search
    "search-d1-weak": _search_variant(depth=1, ally_cost=True, ally_stay=True, lead_weak=0.5),     # lead pair also scored by its weaker member
    "search-d1-simprev": _simprev_variant(sims=4, sim_depth=8),     # preview by playouts of the scorer's top candidates (bot/simpreview.py)
    "search-d1-bw": _search_variant(depth=1, ally_cost=True, ally_stay=True, bring_weights="fit"),
    "search-d1-mtbw": _search_variant(depth=1, ally_cost=True, ally_stay=True, mega_timing="timed", bring_weights="fit"),
    "search-d1-noally": _search_variant(depth=1, ally_status=False),
    "search-d1-rp": _search_variant(depth=1, preview_mode="robust"),
    # replay the real Battle Lab's fixed lineups (benchmarks/lab_lineups.json): -labopp for the lab's opponents, -lab for both sides
    "search-d1-labopp": _lab_variant("SearchLabOpp", ("opp",), depth=1),
    "search-d1-lab": _lab_variant("SearchLab", ("opp", "ours"), depth=1),
    # lab-gap study: the same lineup replay on other pilots (greedy: lineups without a stronger pilot; allystay: our usual pilot)
    "greedy-labopp": _lab_variant("GreedyLabOpp", ("opp",), base="greedy"),
    "search-d1-allystay-labopp": _lab_variant("SearchAllyLabOpp", ("opp",), depth=1, ally_cost=True, ally_stay=True),
    "search-d1-allystay-labours": _lab_variant("SearchAllyLabOurs", ("ours",), depth=1, ally_cost=True, ally_stay=True),
    # the search pilot replaying the Reg M-D lab's lineups (benchmarks/lab_lineups_md.json; diagnostics only, 2026-12-26)
    "greedy-mt-labmd-ours": _lab_variant("GreedyMtLabMdOurs", ("ours",), base="greedy", table="md", ally_cost=True,
                                         ally_stay=True, mega_timing="timed"),
    "greedy-mt-labmd-opp": _lab_variant("GreedyMtLabMdOpp", ("opp",), base="greedy", table="md", ally_cost=True,
                                        ally_stay=True, mega_timing="timed"),
    "search-d1-mode": _search_variant(depth=1, belief="mode"),
    "search-pos": _search_variant(depth=1, leaf="position"),
    "search-minimax": _search_variant(mode="minimax"),
    "search-wide": _search_variant(top_ours=8, top_theirs=8),
}


def _is_float(x: str) -> bool:
    try:
        float(x)
        return True
    except ValueError:
        return False


CALC_RULE_OPTS = {"nopb": "pb", "noendure": "endure",     # `~` options that switch a rule off for one player
                  "nomegastay": "megastay"}
RULE_ON_OPTS = {"megastay": "megastay"}                     # `~` options that switch an opt-in rule on
BOT_OPTS = {"oldcalc": ("nopb", "noendure")}                # shorthands


def make_policy(name: str, ctx: PolicyContext, seed: int | None = None) -> Policy:
    """`<policy>~<opt>~...`: per-player options (`~nopb`, `~noendure`, `~oldcalc` = both: the calc rules before
    2026-12-26; `~megastay` / `~nomegastay`: fix 2 on / off), applied around each of this player's decisions.
    `~nohazards` switches the singles hazard terms off; `~beatup` switches the Beat Up partner combo on (off by default
    since the 2026-12-26 defaults audit; `~nobeatup` = off)."""
    base, *opts = name.split("~")
    if opts:
        flat = [o2 for o in opts for o2 in BOT_OPTS.get(o, (o,))]
        bad = [o for o in flat if o not in CALC_RULE_OPTS and o not in RULE_ON_OPTS and o not in BEHAVIOUR_OPTS]
        if bad:
            raise KeyError(f"unknown policy option(s) {bad} in {name!r}")
        policy = _make_policy(base, ctx, seed)
        policy.calc_off = frozenset(CALC_RULE_OPTS[o] for o in flat if o in CALC_RULE_OPTS)
        policy.calc_on = frozenset(RULE_ON_OPTS[o] for o in flat if o in RULE_ON_OPTS)
        for o in flat:
            if o in BEHAVIOUR_OPTS:
                BEHAVIOUR_OPTS[o](policy)
        policy.label = name
        return policy
    return _make_policy(name, ctx, seed)


BEHAVIOUR_OPTS: dict = {}       # option -> function(policy) that changes its play (filled by bot modules)


def _set_attr(attr: str, value):
    def apply(policy):
        target = getattr(policy, "inner", policy)          # +lab wrappers delegate to the wrapped policy
        setattr(target, attr, value)
        if target is not policy:
            setattr(policy, attr, value)
    return apply


BEHAVIOUR_OPTS["nohazards"] = _set_attr("hazard_model", False)     # singles entry-hazard terms off (A/B, 2026-12-26)
BEHAVIOUR_OPTS["nobeatup"] = _set_attr("beatup_combo", False)      # Beat Up partner combo off (A/B, 2026-12-26)
BEHAVIOUR_OPTS["beatup"] = _set_attr("beatup_combo", True)         # ... on: opt-in since the defaults audit (2026-12-26)


def _make_policy(name: str, ctx: PolicyContext, seed: int | None = None) -> Policy:
    """`<policy>+lab<pct>` plays the lab-like team preview (bot/labbring.py) in pct% of battles, e.g. `search-d1-allystay+lab50`;
    `+lab<pct>b<beta>` sets β explicitly (`b0` = uniform random bring). Singles ignore `+lab<pct>` without an explicit β."""
    base, _, suffix = name.partition("+lab")
    pct, _, beta = suffix.partition("b")         # `+lab<pct>b<beta>`: an explicit β for bring and lead (needed in singles)
    if suffix and base in POLICIES and pct.isdigit() and 0 <= int(pct) <= 100 and (not beta or _is_float(beta)):
        from .bot.labbring import with_lab_bring
        b = float(beta) if beta else None
        policy = with_lab_bring(POLICIES[base](ctx, seed), int(pct) / 100, b, b)
        policy.label = name
        return policy
    if name not in POLICIES:
        raise KeyError(f"unknown policy {name!r}; known: {', '.join(POLICIES)}")
    policy = POLICIES[name](ctx, seed)
    policy.label = name        # used for the bot's Showdown username (names.policy_tag)
    return policy


def policy_context(spec) -> PolicyContext:
    """Context for a FormatSpec: format dex + an unconstrained usage pool as the prior."""
    from .pool import CandidatePool
    from .stats import load_usage
    dex = Dex.load(spec.sim_format)
    return PolicyContext(dex, CandidatePool.build(load_usage(spec), dex))


# --- player adapter ------------------------------------------------------------

@dataclass
class _Tracking:
    megas: dict[str, list[str]] = field(default_factory=dict)    # battle tag -> mega lines
    preview: dict[str, str] = field(default_factory=dict)         # battle tag -> /team command
    brought: dict[str, tuple[str, ...]] = field(default_factory=dict)
    played: dict[str, tuple[str, ...]] = field(default_factory=dict)  # battle tag -> species actually sent, leads first
    errors: dict[str, list[str]] = field(default_factory=dict)
    switched_in: dict[str, dict[str, list[str]]] = field(default_factory=dict)  # tag -> side -> species
    log: dict[str, list[list[str]]] | None = None   # raw protocol per battle, when enabled
    items: dict = field(default_factory=dict)       # battle tag -> ItemObserver (itemuse.py)
    matter_teams: tuple | None = None               # (our team, their team) when the item-matter diagnostic is on (itemmatter.py)
    matter: dict = field(default_factory=dict)      # battle tag -> MatterTracker
    seeded: set[str] = field(default_factory=set)
    announced: set[str] = field(default_factory=set)
    recent: dict = field(default_factory=dict)      # battle tag -> deque of the last protocol lines (hang reports)
    seeds: dict = field(default_factory=dict)       # battle tag -> CRN battle seed
    think: dict = field(default_factory=dict)       # battle tag -> [decisions, total s, max s, turn of the max]
    dropped: collections.OrderedDict = field(default_factory=collections.OrderedDict)  # tags forgotten by drop_finished (bounded)
    stray: int = 0                                  # messages ignored because their battle was already dropped


DROPPED_KEEP = 4096         # finished-battle tags remembered so their late messages are ignored
RECENT_LINES = 40           # protocol lines kept per battle for hang reports
SLOW_DECISION = 10.0        # s: a single decision this slow is logged with the battle's state
HANG_LOG: Path | None = Path(os.environ["TF_HANG_LOG"]) if os.environ.get("TF_HANG_LOG") else None  # hang reports (JSONL); None = data/runs/hangs.jsonl; env TF_HANG_LOG reaches worker processes


def install_bare_name_fallback(battle) -> None:
    """Resolve bare identifiers of regional formes (and other formes Showdown names after the base species).

    Showdown names an un-nicknamed Arcanine-Hisui "Arcanine" in battle messages, while poke-env keys the member from the
    team sheet / preview as "Arcanine-Hisui". `get_pokemon` re-matches such names only through a details string, so
    paths that look a Pokemon up by identifier alone (`_pressure_on` -> `_get_target_mon`) miss it and try to add a
    seventh member (ValueError "team already has 4 pokemons"). Here an unknown identifier with no details resolves to
    the one member of that side whose base species it names, before poke-env would create a new Pokemon."""
    orig = battle.get_pokemon

    def get_pokemon(identifier: str, force_self_team: bool = False, details: str = "", request=None):
        if not details and not request and len(identifier) > 3:
            ident = identifier[:2] + identifier[3:] if identifier[3] != " " else identifier
            if ident not in battle._team and ident not in battle._opponent_team:
                mine = ident[:2] == battle.player_role or force_self_team
                team = battle._team if mine else battle._opponent_team
                name = ident[3:].strip()
                hits = [m for m in team.values() if m.identifies_as(name)]
                if len(hits) == 1:
                    return hits[0]
        return orig(identifier, force_self_team=force_self_team, details=details, request=request)

    battle.get_pokemon = get_pokemon


class PolicyPlayer(Player):
    def __init__(self, policy: Policy, bring: int, dex: Dex | None = None, **kwargs):
        super().__init__(**kwargs)
        self.dex = dex
        self.policy = policy
        self.bring = bring  # from the format's rules; poke-env doesn't know it for these formats
        self.tracking = _Tracking()
        self.crn = None            # tag -> int seed, set by MatchRunner.play for common random numbers
        self.crn_salt = 0          # keeps the two sides' policy generators apart
        self.crn_reseed = False    # this player sends the /editbattle reseed
        self.on_room = None        # called with the battle's room id the first time we see it
        self._rename: tuple[str, asyncio.Event, dict] | None = None
        self._orig_handle = self.ps_client._handle_message
        self.ps_client._handle_message = self._handle_ps_message

    async def _create_battle(self, split_message):
        battle = await super()._create_battle(split_message)
        if not getattr(battle, "_bare_name_fallback", False):
            install_bare_name_fallback(battle)
            battle._bare_name_fallback = True
        if getattr(battle, "_tf_hits", None) is None:
            from .bot.state import HitCounter
            battle._tf_hits = HitCounter()      # Rage Fist hit counts (bot/state.py)
        return battle

    async def _handle_ps_message(self, message: str):
        """Watch for the server's answer to a rename (|updateuser| accepted, |nametaken| refused) before poke-env
        sees it: poke-env treats |nametaken| as fatal and would stop listening."""
        pending = self._rename
        if pending is not None:
            want, event, result = pending
            for line in message.splitlines():
                if line.startswith("|nametaken|"):
                    result["ok"] = False
                    event.set()
                    return
                if line.startswith("|updateuser|") and to_id(line.split("|")[2]) == want:
                    result["ok"] = True
                    event.set()
        await self._orig_handle(message)

    async def rename(self, name: str, tries: int = 6) -> str:
        """Log in under `name` (between matchups, with no battle running); on a taken name, retry with a new token.
        poke-env runs its connection on its own event loop, so the work happens there."""
        return await handle_threaded_coroutines(self._rename_in_loop(name, tries), POKE_LOOP)

    async def _rename_in_loop(self, name: str, tries: int) -> str:
        await self.ps_client.wait_for_login()
        for attempt in range(tries):
            candidate = name if attempt == 0 else name[:-4] + names.new_process_token() + name[-2:]
            old = self.ps_client._account_configuration
            event, result = asyncio.Event(), {"ok": False}
            self._rename = (to_id(candidate), event, result)
            self.ps_client._account_configuration = AccountConfiguration(candidate, None)
            await self.ps_client.send_message(f"/trn {candidate},0,")
            try:
                await asyncio.wait_for(event.wait(), 10)
            finally:
                self._rename = None
            if result["ok"]:
                return candidate
            self.ps_client._account_configuration = old
        raise RuntimeError(f"could not rename to {name!r}")

    def choose_move(self, battle: AbstractBattle):
        t0 = time.perf_counter()
        with calc_rules(getattr(self.policy, "calc_off", None), getattr(self.policy, "calc_on", None)):
            order = self.policy.choose_move(battle)
        dt = time.perf_counter() - t0
        st = self.tracking.think.setdefault(battle.battle_tag, [0, 0.0, 0.0, 0])
        st[0] += 1
        st[1] += dt
        if dt > st[2]:
            st[2], st[3] = dt, battle.turn
        if dt > SLOW_DECISION:
            try:
                path = (HANG_LOG or Path("data/runs/hangs.jsonl")).with_name("slow_decisions.jsonl")
                with path.open("a") as fh:
                    fh.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "tag": battle.battle_tag,
                                         "turn": battle.turn, "seconds": round(dt, 2),
                                         "policy": getattr(self.policy, "label", None),
                                         "seed": self.tracking.seeds.get(battle.battle_tag),
                                         "last": list(self.tracking.recent.get(battle.battle_tag, ()))}) + "\n")
            except OSError:
                pass
            log.warning("slow decision: %.1fs in %s turn %d (%s): %s vs %s", dt, battle.battle_tag, battle.turn,
                        getattr(self.policy, "label", "?"),
                        [m.species for m in battle.active_pokemon if m] if isinstance(battle.active_pokemon, list)
                        else getattr(battle.active_pokemon, "species", None),
                        [m.species for m in battle.opponent_active_pokemon if m] if isinstance(battle.opponent_active_pokemon, list)
                        else getattr(battle.opponent_active_pokemon, "species", None))
        return order

    def teampreview(self, battle: AbstractBattle):
        # Showdown sends the preview request twice in these formats (the open-team-sheet
        # flow); decide once per battle and resend the same choice.
        tag = battle.battle_tag
        if tag not in self.tracking.preview:
            with calc_rules(getattr(self.policy, "calc_off", None), getattr(self.policy, "calc_on", None)):
                cmd = self.policy.teampreview(battle, self.bring)
            mons = list(battle.team.values())
            slots = [int(ch) for ch in cmd.split()[-1] if ch.isdigit()]
            self.tracking.preview[tag] = cmd
            self.tracking.played[tag] = tuple(mons[i - 1].species for i in slots[: self.bring])
            own = getattr(self.policy, "own_bring", None)      # lab-like preview: bring rates follow our scorer's own choice
            self.tracking.brought[tag] = (own[tag] if own and tag in own
                                          else tuple(mons[i - 1].species for i in slots[: self.bring]))
        return self.tracking.preview[tag]

    async def _handle_battle_message(self, split_messages):
        tag = split_messages[0][0][1:] if split_messages and split_messages[0] else ""
        if tag and tag in self.tracking.dropped:
            # a late message (e.g. a post-game line or a room deinit) for a battle drop_finished already forgot: handling
            # it would re-seed the policy and re-create the battle and its tracking entries, which then never get freed
            self.tracking.stray += 1
            return None
        if self.on_room is not None and tag and tag not in self.tracking.announced:
            self.tracking.announced.add(tag)
            self.on_room(tag)
        crn = self.crn
        if crn is not None and tag and tag not in self.tracking.seeded:
            self.tracking.seeded.add(tag)
            seed = crn(tag)
            self.tracking.seeds[tag] = seed
            if hasattr(self.policy, "begin_battle"):
                self.policy.begin_battle(tag, seed ^ self.crn_salt)
            if self.crn_reseed:    # one side resets the battle's PRNG before the first decision
                digest = hashlib.sha256(f"battle{seed}".encode()).hexdigest()
                await self.ps_client.send_message(f"/editbattle reseed sodium,{digest}", tag)
        if self.tracking.log is not None:
            self.tracking.log.setdefault(tag, []).extend(m for m in split_messages[1:] if len(m) > 1)
        if tag:
            buf = self.tracking.recent.get(tag)
            if buf is None:
                buf = self.tracking.recent[tag] = collections.deque(maxlen=RECENT_LINES)
            buf.extend("|".join(m)[:300] for m in split_messages[1:] if len(m) > 1 and m[1] != "request")
        counter = getattr(self.battles.get(tag), "_tf_hits", None) if tag else None
        if counter is not None:
            for msg in split_messages[1:]:
                counter.feed(msg)
        if tag:
            obs = self.tracking.items.get(tag)
            if obs is None and self.dex is not None:
                from .itemuse import ItemObserver
                obs = self.tracking.items[tag] = ItemObserver(self.dex)
            if obs is not None:
                for msg in split_messages[1:]:
                    obs.feed(msg)
            if self.tracking.matter_teams is not None and self.dex is not None:
                mt = self.tracking.matter.get(tag)
                if mt is None:
                    from .itemmatter import MatterTracker
                    mt = self.tracking.matter[tag] = MatterTracker(self.dex, *self.tracking.matter_teams, self.username)
                for msg in split_messages[1:]:
                    mt.feed(msg)
        for msg in split_messages:
            if len(msg) > 2 and msg[1] == "-mega":
                self.tracking.megas.setdefault(tag, []).append(msg[2])
            elif len(msg) > 3 and msg[1] in ("switch", "drag"):
                side, species = msg[2][:2], msg[3].split(",")[0]
                sp = self.dex.species.get(to_id(species)) if self.dex else None
                species = sp["outOfBattle"] if sp else species   # record the team-sheet species
                seen = self.tracking.switched_in.setdefault(tag, {}).setdefault(side, [])
                if species not in seen:
                    seen.append(species)
            elif len(msg) > 2 and msg[1] == "error":
                self.tracking.errors.setdefault(tag, []).append("|".join(msg[2:]))
        return await super()._handle_battle_message(split_messages)


# --- results -------------------------------------------------------------------

@dataclass(frozen=True)
class GameResult:
    battle_tag: str
    winner: str | None              # "a" | "b" | None (tie)
    turns: int
    brought_a: tuple[str, ...]      # species chosen at team preview
    brought_b: tuple[str, ...]      # opponent species that entered the field
    mega_a: str | None              # who Mega Evolved (pokemon ident) for each side
    mega_b: str | None
    errors: tuple[str, ...] = ()
    fired_a: tuple[str, ...] = ()           # species ids of our members whose item did something this game (itemuse.py)
    items_a: tuple[tuple[str, bool | None], ...] = ()   # species id -> fired / None (unobservable item), for every member
    matter_a: tuple = ()                    # (species id, P(item mattered), rule) per member, when the item-matter diagnostic is on (itemmatter.py)


@dataclass
class MatchResult:
    team_a: Team
    team_b: Team
    format: str
    games: list[GameResult]

    @property
    def wins_a(self) -> int:
        return sum(g.winner == "a" for g in self.games)

    @property
    def wins_b(self) -> int:
        return sum(g.winner == "b" for g in self.games)

    @property
    def ties(self) -> int:
        return sum(g.winner is None for g in self.games)

    def summary(self) -> str:
        n = len(self.games)
        turns = sum(g.turns for g in self.games) / max(n, 1)
        return (f"{self.team_a.name or 'A'} vs {self.team_b.name or 'B'} [{self.format}] "
                f"{self.wins_a}-{self.wins_b}-{self.ties} over {n} games, avg {turns:.1f} turns")


class InvalidTeamError(ValueError):
    pass


# --- runner --------------------------------------------------------------------

_counter = 0
PROCESS_TOKEN = names.new_process_token()     # a BattlePool worker overrides this with its own index
_serial = 0


def _account(prefix: str) -> AccountConfiguration:
    global _counter
    _counter += 1
    return AccountConfiguration(f"{prefix}{random.randrange(36**4):04x}{_counter}"[:18], None)


class MatchRunner:
    """A pair of connected players for one format; reuse it for many matchups."""

    def __init__(self, sim_format: str, policy_a: Policy | None = None, policy_b: Policy | None = None,
                 *, concurrency: int = 10, server: ServerConfiguration = LocalhostServerConfiguration,
                 validate: bool = True, log_level: int = logging.WARNING, sheets: str = "open"):
        assert sheets in ("open", "closed")
        self.sheets = sheets      # "closed": both players reject open team sheets, so a bot sees only species at preview
        self.format = sim_format
        self.validate = validate
        self.dex = Dex.load(sim_format)
        common = dict(battle_format=sim_format, server_configuration=server, bring=self.dex.format.picked_team_size,
                      dex=self.dex,
                      max_concurrent_battles=concurrency, log_level=log_level,
                      accept_open_team_sheet="vgc" in sim_format and sheets == "open")
        self.player_a = PolicyPlayer(policy_a or RandomPolicy(), account_configuration=_account("tfa"), **common)
        self.player_b = PolicyPlayer(policy_b or RandomPolicy(), account_configuration=_account("tfb"), **common)
        self._validated: dict[tuple, list[str]] = {}
        self.announce = None      # callable(room id, "user [team id]" a, "user [team id]" b): print a battle's room
        self.names: dict[str, dict] = {}     # username -> {"id", "policy", "members"} for every name this runner used
        self.rename_players = True           # readable per-matchup usernames (names.py)
        # False: drop finished battles (poke-env Battle objects, ~85 KB each per player) and their tracking entries at the
        # start of each play(). A long-lived runner that keeps them grows ~170 MB per 1,000 games, which is what made the
        # 2026-12-25 islands swap and time out late in each island (results/2026-12-26-singles-bot-fixes.md). Callers
        # that read battles or tracking after play() (exploit check, judge lineups, logged runs) keep the default.
        self.keep_battles = True

    async def _name_players(self, team_a: Team, team_b: Team) -> None:
        """Rename both players for this matchup: `<team tag> <policy> <token+serial>` (names.py)."""
        global _serial
        for player, team in ((self.player_a, team_a), (self.player_b, team_b)):
            _serial += 1
            label = getattr(player.policy, "label", None)
            player_name = await player.rename(names.username(team, label, PROCESS_TOKEN, _serial))
            info = names.describe(team, label)
            self.names[player_name] = info
            log = os.environ.get("TEAMFINDER_NAME_LOG")
            if log:
                with open(log, "a", encoding="utf-8") as fh:     # one short line per rename: safe across workers
                    fh.write(json.dumps({"user": player_name, **info}) + "\n")

    def check_teams(self, *teams: Team) -> None:
        todo = [t for t in teams if t.key() not in self._validated]
        for t, probs in zip(todo, showdown.validate_teams(self.format, [t.to_showdown() for t in todo])):
            self._validated[t.key()] = probs
        bad = {t.name or "?": self._validated[t.key()] for t in teams if self._validated[t.key()]}
        if bad:
            raise InvalidTeamError(f"Illegal in {self.format}: {bad}")

    async def play(self, team_a: Team, team_b: Team, n_games: int = 1, timeout: float | None = None, *,
                   crn: int | None = None, first_game: int = 0, crn_shared: bool = False) -> MatchResult:
        """Play n_games. `crn_shared`: the seeds depend on (crn, opponent team, k) only, so different teams of ours face
        the same opponent with the same battle seeds (cross-team pairing; the dice diverge once the play differs). With `crn`, game k of this matchup (k = first_game, first_game + 1, ...) gets a battle PRNG
        seed and policy seeds derived from (crn, both teams, k) alone, so the same matchup played by two different
        policies sees the same dice (until the decisions differ). Needs `forcewin` for the default group in
        Showdown's config.js (see the README)."""
        if not self.keep_battles:
            self.drop_finished()
        if self.validate:
            self.check_teams(team_a, team_b)   # an illegal team makes Showdown drop the challenge silently
        for player, team in ((self.player_a, team_a), (self.player_b, team_b)):
            player.update_team(team.to_showdown())
            if hasattr(player.policy, "on_team"):
                player.policy.on_team(team)   # the bot knows its own spreads
        if self.player_a.tracking.matter_teams is not None:      # the item-matter diagnostic is on: it needs both real teams
            self.player_a.tracking.matter_teams = (team_a, team_b)
        if crn is None:
            for player in (self.player_a, self.player_b):
                player.crn = None
                player.crn_reseed = False
        else:
            mine = "shared" if crn_shared else sorted(map(str, team_a.key()))
            key = f"{crn}|{mine}|{sorted(map(str, team_b.key()))}"
            ordinals: dict[str, int] = {}

            def seed_for(tag: str) -> int:
                k = ordinals.setdefault(tag, first_game + len(ordinals))
                return int(hashlib.sha256(f"{key}|{k}".encode()).hexdigest()[:12], 16)
            for player, salt in ((self.player_a, 0x5A5A5A), (self.player_b, 0xA5A5A5)):
                player.crn, player.crn_salt, player.crn_reseed = seed_for, salt, player is self.player_a
        if self.rename_players:
            await self._name_players(team_a, team_b)
        label_a = f"{self.player_a.username} [{names.describe(team_a, getattr(self.player_a.policy, 'label', None))['id']}]"
        label_b = f"{self.player_b.username} [{names.describe(team_b, getattr(self.player_b.policy, 'label', None))['id']}]"
        self.player_a.on_room = None if self.announce is None else (lambda tag: self.announce(tag, label_a, label_b))
        before = set(self.player_a.battles)
        coro = self.player_a.battle_against(self.player_b, n_battles=n_games)
        limit = timeout or 60 + 5 * n_games
        t0 = time.perf_counter()
        try:
            await asyncio.wait_for(coro, limit)
        except asyncio.TimeoutError:
            self.report_hang(team_a, team_b, before, limit, time.perf_counter() - t0, crn=crn, first_game=first_game,
                             crn_shared=crn_shared)
            raise
        games = [self._result(tag, b, team_a) for tag, b in self.player_a.battles.items() if tag not in before]
        self._forget(set(self.player_a.battles) - before)
        return MatchResult(team_a, team_b, self.format, games)

    def drop_finished(self) -> int:
        """Forget every finished battle of both players (Battle objects and per-battle tracking); returns the count."""
        n = 0
        for p in (self.player_a, self.player_b):
            done = [tag for tag, b in p._battles.items() if b.finished]
            for tag in done:
                del p._battles[tag]
                for d in (p.tracking.megas, p.tracking.preview, p.tracking.brought, p.tracking.played, p.tracking.errors,
                          p.tracking.switched_in, p.tracking.items, p.tracking.matter, p.tracking.recent, p.tracking.seeds,
                          p.tracking.think):
                    d.pop(tag, None)
                p.tracking.seeded.discard(tag)
                p.tracking.announced.discard(tag)
                p.tracking.dropped[tag] = None
                if len(p.tracking.dropped) > DROPPED_KEEP:
                    p.tracking.dropped.popitem(last=False)
                if hasattr(p.policy, "end_battle"):
                    p.policy.end_battle(tag)
                if p.tracking.log is not None:
                    p.tracking.log.pop(tag, None)
            n += len(done)
        return n

    def _forget(self, tags) -> None:
        for p in (self.player_a, self.player_b):
            for tag in tags:
                p.tracking.recent.pop(tag, None)
                p.tracking.think.pop(tag, None)
                p.tracking.seeds.pop(tag, None)

    def report_hang(self, team_a: Team, team_b: Team, before: set, limit: float, waited: float, **crn_args) -> dict:
        """Append what is known about a matchup that timed out to HANG_LOG (JSONL) and log a summary: both teams and
        policies, CRN arguments and battle seeds, and per unfinished battle its turn, the last protocol lines and
        the slowest decision of each side. `waited` far above `limit` means the event loop itself was blocked
        (a decision that never returned control), not a battle waiting on the server."""
        battles = []
        for tag, b in self.player_a.battles.items():
            if tag in before or b.finished:
                continue
            battles.append({
                "tag": tag, "turn": b.turn, "seed": self.player_a.tracking.seeds.get(tag),
                "last_a": list(self.player_a.tracking.recent.get(tag, ())),
                "last_b": list(self.player_b.tracking.recent.get(tag, ()))[-5:],
                "think_a": self.player_a.tracking.think.get(tag), "think_b": self.player_b.tracking.think.get(tag),
                "waiting_a": bool(b.move_on_next_request) if hasattr(b, "move_on_next_request") else None,
            })
        rec = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "format": self.format, "limit_s": limit, "waited_s": round(waited, 1),
               "policy_a": getattr(self.player_a.policy, "label", None), "policy_b": getattr(self.player_b.policy, "label", None),
               "user_a": self.player_a.username, "user_b": self.player_b.username,
               "team_a": team_a.to_showdown(), "team_b": team_b.to_showdown(), "name_a": team_a.name, "name_b": team_b.name,
               "crn": crn_args, "battles": battles}
        path = HANG_LOG or Path("data/runs/hangs.jsonl")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a") as fh:
                fh.write(json.dumps(rec) + "\n")
        except OSError as e:
            log.warning("could not write hang report: %r", e)
        log.warning("hung matchup %s vs %s after %.0fs (limit %.0fs): %d unfinished battle(s) %s; report in %s",
                    team_a.name, team_b.name, waited, limit, len(battles),
                    [(x["tag"], x["turn"], x["think_a"], x["think_b"]) for x in battles], path)
        return rec

    def _result(self, tag: str, b: AbstractBattle, team_a: Team | None = None) -> GameResult:
        role_a = b.player_role or "p1"
        megas = self.player_a.tracking.megas.get(tag, [])
        mega_a = next((m for m in megas if m.startswith(role_a)), None)
        mega_b = next((m for m in megas if not m.startswith(role_a)), None)
        errors = tuple(self.player_a.tracking.errors.get(tag, []) + self.player_b.tracking.errors.get(tag, []))
        observer = self.player_a.tracking.items.pop(tag, None)
        items = tuple(observer.fired(role_a, team_a).items()) if observer is not None and team_a is not None else ()
        tracker = self.player_a.tracking.matter.pop(tag, None)
        matter = tuple((k, v[0], v[1]) for k, v in tracker.matter().items()) if tracker is not None else ()
        return GameResult(
            battle_tag=tag, winner="a" if b.won else ("b" if b.lost else None), turns=b.turn,
            brought_a=self.player_a.tracking.brought.get(tag, ()),
            brought_b=tuple(self.player_a.tracking.switched_in.get(tag, {}).get(
                "p2" if role_a == "p1" else "p1", [])),
            mega_a=mega_a, mega_b=mega_b, errors=errors,
            fired_a=tuple(k for k, v in items if v), items_a=items, matter_a=matter,
        )


def play_match(team_a: Team, team_b: Team, sim_format: str, n_games: int = 1,
               policy_a: Policy | None = None, policy_b: Policy | None = None,
               concurrency: int = 10) -> MatchResult:
    """Synchronous one-shot helper (starts the server if needed)."""
    showdown.ensure_server()

    async def go():
        runner = MatchRunner(sim_format, policy_a, policy_b, concurrency=concurrency)
        return await runner.play(team_a, team_b, n_games)

    return asyncio.run(go())
