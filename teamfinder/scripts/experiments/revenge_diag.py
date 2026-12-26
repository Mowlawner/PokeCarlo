"""Part 1 of benchmarks/preregistered/revenge_scorer_protocol.md: why the singles bring scorer undervalues Scarf revenge-killers.

  revenge_diag.py run        # 5 teams x (own pick, holder forced), 34 x 10, CRN 1, logged; own arm records scorer values
  revenge_diag.py analyse    # per-member values, bring-value gaps, what the forced holder did, paired "forcing won" sample

Run under `nice -n 19`; 2 concurrent battles.
"""
from __future__ import annotations

import asyncio, itertools, json, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.bot.forced import ForcedSearch                                  # noqa: E402
from teamfinder.dex import to_id                                                # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from lab_1b import rate                                                         # noqa: E402

DIR = Path("data/runs/revenge_diag")
PILOT = "search-d1-allystay"
KW = dict(depth=1, ally_cost=True, ally_stay=True)
GAMES = 10
TEAMS = {   # name: (team, holder, force lineup or None)
    "I1T5": ("Search Singles/Island 1 Top 5 (g6-92) (19-opp held-out 74%)", "Garchomp", None),
    "I2T1": ("Search Singles/Island 2 Top 1 (g6-36) (19-opp held-out 79%)", "Basculegion", None),
    "I2T3": ("Search Singles/Island 2 Top 3 (g6-39) (19-opp held-out 79%)", "Basculegion", None),
    "I1T1": ("Search Singles/Island 1 Top 1 (g2-91) (19-opp held-out 66%)", "Staraptor", None),
    "Takeout": ("Search Singles/Island 2 Top 4 (g6-42) (19-opp held-out 82%)", "Quaquaval", ("Quaquaval", "Charizard", "Mimikyu")),
}
WON = ("I1T5", "I2T1", "I2T3")
DIAG: dict[str, dict] = {}


class Recording(ForcedSearch):
    """Plays like the default pilot (or forced) and records the scorer's per-member values and bring values per preview."""
    holder: str | None = None

    def _preview_choice(self, battle_, bring):
        order = super()._preview_choice(battle_, bring)
        lp = self.last_preview
        names = [to_id(n) for n in lp["names"]]
        m = len(lp["foes"]) or 1
        subs = list(itertools.combinations(range(len(names)), min(bring, len(names))))
        val = {s: sum(lp["parts"](s).values()) for s in subs}
        best = max(subs, key=val.get)
        h = next(i for i, n in enumerate(names) if n.startswith(to_id(self.holder)))
        hbest = max((s for s in subs if h in s), key=val.get)
        ranked = sorted(subs, key=lambda s: -val[s])
        DIAG[battle_.battle_tag] = {
            "foes": [to_id(f) for f in lp["foes"]],
            "members": {n: {"matchup": sum(lp["matchup"][i]) / m, "off": sum(lp["off"][i]) / m, "dfn": sum(lp["dfn"][i]) / m,
                            "support": lp["support"][i], "lead": lp["lead_value"]((i,), best),
                            "per_foe": [[round(lp["off"][i][j], 3), round(lp["dfn"][i][j], 3)] for j in range(m)]}
                        for i, n in enumerate(names)},
            "own": {"members": [names[i] for i in best], "value": val[best], "parts": lp["parts"](best)},
            "holder_best": {"members": [names[i] for i in hbest], "value": val[hbest], "rank": ranked.index(hbest) + 1,
                            "parts": lp["parts"](hbest)}}
        return order


def _policy(name, forced):
    tn, holder, force = TEAMS[name]

    def make(ctx, seed=None):
        p = Recording(ctx.dex, ctx.prior, seed=seed, **KW)
        p.holder = holder
        if forced:
            p.force, p.force_include = force, (None if force else (holder,))
        return p
    return make


for _n in TEAMS:
    battle.POLICIES[f"rd-{_n.lower()}-own"] = _policy(_n, False)
    battle.POLICIES[f"rd-{_n.lower()}-forced"] = _policy(_n, True)


def run():
    showdown.ensure_server(); DIR.mkdir(parents=True, exist_ok=True)
    spec = get_format("singles-md"); ctx = battle.policy_context(spec)
    opps = [t for _, _, t in pkmnteams.held_out("singles-md")]; assert len(opps) == 34
    tf = TeamFile.load("my_teams.txt")
    for name, (tn, holder, force) in TEAMS.items():
        for arm in ("own", "forced"):
            out = DIR / f"{name}-{arm}.json"
            if out.exists():
                continue

            async def go():
                ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=f"rd-{name.lower()}-{arm}", opponent_policy=PILOT,
                               games_per_opponent=GAMES, concurrency=2, cache=ResultCache(DIR / f"{name}-{arm}.sqlite"), crn=1)
                runner = await ev._get_runner()
                runner.player_a.tracking.log = {}
                DIAG.clear()
                t0 = time.perf_counter()
                r = await ev.evaluate(tf.get(tn))
                data = {"opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups}, "username": runner.player_a.username,
                        "logs": runner.player_a.tracking.log, "diag": dict(DIAG)}
                out.write_text(json.dumps(data))
                print(f"{name:8} {arm:7} {rate(data['opp'])[0]:5.1f}%  {len(data['logs'])} logs  {time.perf_counter() - t0:.0f}s", flush=True)
            asyncio.run(go())


# ---- log reading -----------------------------------------------------------------------------------

def _num(tag):
    return int(re.search(r"(\d+)$", tag).group(1))


def keyed(data):
    """(foe species, k-th game against that team) -> tag, ordered by battle number."""
    out, seen = {}, Counter()
    for tag, lg in sorted(data["logs"].items(), key=lambda kv: _num(kv[0])):
        me = _side(lg, data["username"])
        foes = tuple(sorted(m[3].split(",")[0] for m in lg if len(m) > 3 and m[1] == "poke" and m[2] != me))
        out[(foes, seen[foes])] = tag
        seen[foes] += 1
    return out


def _side(lg, username):
    pre = username.rsplit(" ", 1)[0]
    return next((m[2] for m in lg if len(m) > 3 and m[1] == "player" and m[3].rsplit(" ", 1)[0] == pre), "p1")


def holder_story(lg, username, holder):
    """What our `holder` did in one game: brought, KOs, revenge KOs, last alive, fainted, turns on field, won, lineup.

    A KO is a foe dropping to 0 from a direct hit (no "[from]") right after the holder's move. A revenge KO is a KO on the
    holder's first move after it came in to replace a fainted teammate. Last alive: two of our three have fainted, it hasn't."""
    me = _side(lg, username)
    hid = to_id(holder)
    s = {"brought": False, "kos": 0, "revenge": 0, "last_alive": False, "last_alive_won": False, "fainted": False,
         "turns": 0, "won": False, "sent": [], "led": False, "replace_entries": 0}
    active, pending, entry_replace, first_move, credit, faints = None, False, False, False, None, 0
    for m in lg:
        if len(m) < 3:
            continue
        kind, who = m[1], m[2]
        if kind in ("switch", "drag") and who.startswith(me):
            active = to_id(m[3].split(",")[0])
            if active not in s["sent"]:
                s["sent"].append(active)
            if active.startswith(hid):
                s["brought"] = True
                s["led"] = s["led"] or len(s["sent"]) == 1
                entry_replace, first_move = pending, True
                s["replace_entries"] += pending
            pending = False
        elif kind == "turn":
            credit = None
            if active and active.startswith(hid):
                s["turns"] += 1
        elif kind == "move":
            credit = None
            if who.startswith(me) and active and active.startswith(hid):
                credit = "first" if first_move else "later"
                first_move = False
        elif kind == "-damage" and not who.startswith(me) and m[3].startswith("0") and credit and not any("[from]" in x for x in m[4:]):
            s["kos"] += 1
            if credit == "first" and entry_replace:
                s["revenge"] += 1
        elif kind == "faint" and who.startswith(me):
            faints += 1
            if active and active.startswith(hid):
                s["fainted"] = True
            else:
                pending = True
                if faints >= 2 and not s["fainted"]:
                    s["last_alive"] = True          # confirmed below: only if the holder was in the bring
        elif kind == "win":
            s["won"] = who.rsplit(" ", 1)[0] == username.rsplit(" ", 1)[0]
    s["last_alive"] = s["last_alive"] and s["brought"]
    s["last_alive_won"] = s["last_alive"] and s["won"]
    return s


def hid_in(sent, hid):
    return any(x.startswith(hid) for x in sent)


def analyse():
    lines = []
    P = lambda *a: lines.append(" ".join(str(x) for x in a))
    for name, (tn, holder, force) in TEAMS.items():
        own, frc = (json.loads((DIR / f"{name}-{a}.json").read_text()) for a in ("own", "forced"))
        ro, rf = rate(own["opp"]), rate(frc["opp"])
        P(f"\n===== {name} (holder {holder}{', forced lineup ' + '+'.join(force) if force else ', force_include'}): "
          f"own {ro[0]:.1f} [{ro[1]:.1f}, {ro[2]:.1f}]  forced {rf[0]:.1f} [{rf[1]:.1f}, {rf[2]:.1f}]  (34 x {GAMES})")
        dg = list(own["diag"].values())
        mems = list(dg[0]["members"])
        P("  scorer mean per-member values over own-arm previews:")
        for n in mems:
            vals = {f: sum(d["members"][n][f] for d in dg) / len(dg) for f in ("matchup", "off", "dfn", "support", "lead")}
            brought = sum(1 for d in dg if n in d["own"]["members"]) / len(dg)
            P(f"    {n:18} matchup {vals['matchup']:+.3f}  off {vals['off']:.3f}  dfn {vals['dfn']:.3f}  support {vals['support']:.2f}"
              f"  lead {vals['lead']:+.3f}  in own bring {100 * brought:.0f}%")
        gap = [d["own"]["value"] - d["holder_best"]["value"] for d in dg]
        rank = Counter(d["holder_best"]["rank"] for d in dg)
        parts = {k: sum(d["own"]["parts"][k] - d["holder_best"]["parts"][k] for d in dg) / len(dg) for k in dg[0]["own"]["parts"]}
        P(f"  best bring minus best holder-including bring: mean {sum(gap) / len(gap):.3f} (0 = holder in our best); "
          f"holder-bring rank: {dict(sorted(rank.items())[:6])}")
        P("    per part (own - holder): " + "  ".join(f"{k} {v:+.3f}" for k, v in parts.items()))
        # what the holder did, forced arm (all games) and own arm (games where it was brought)
        hid = to_id(holder)
        for arm, data in (("forced", frc), ("own", own)):
            st = [holder_story(lg, data["username"], holder) for lg in data["logs"].values()]
            b = [x for x in st if x["brought"]]
            if not b:
                P(f"  {arm}: holder never sent out"); continue
            n = len(b)
            P(f"  {arm}: holder on the field in {n}/{len(st)} games; KOs/game {sum(x['kos'] for x in b) / n:.2f}; "
              f"revenge KOs/game {sum(x['revenge'] for x in b) / n:.2f}; led {sum(x['led'] for x in b)}; "
              f"last alive {sum(x['last_alive'] for x in b)} (won {sum(x['last_alive_won'] for x in b)}); fainted {sum(x['fainted'] for x in b)}; "
              f"turns on field {sum(x['turns'] for x in b) / n:.1f}; win rate when on field {100 * sum(x['won'] for x in b) / n:.1f}%")
        # paired games
        ko, kf = keyed(own), keyed(frc)
        want = (True, False) if name in WON else (False, True)      # (forced won, own won)
        pairs = []
        for key in ko:
            if key not in kf:
                continue
            so = holder_story(own["logs"][ko[key]], own["username"], holder)
            sf = holder_story(frc["logs"][kf[key]], frc["username"], holder)
            if (sf["won"], so["won"]) == want:
                pairs.append((key, ko[key], so, sf))
        flips = Counter((holder_story(frc["logs"][kf[k]], frc["username"], holder)["won"], holder_story(own["logs"][ko[k]], own["username"], holder)["won"]) for k in ko if k in kf)
        P(f"  paired seeds (forced won, own won): {dict(flips)}")
        agg = [p[3] for p in pairs]
        if agg:
            n = len(agg)
            P(f"  in the {n} seeds where forcing {'won' if name in WON else 'lost'}: holder KOs/game {sum(x['kos'] for x in agg) / n:.2f}, "
              f"revenge KOs {sum(x['revenge'] for x in agg)}, last alive {sum(x['last_alive'] for x in agg)}, fainted {sum(x['fainted'] for x in agg)}")
        for key, tag, so, sf in pairs[:8]:
            d = own["diag"].get(tag)
            P(f"    vs {', '.join(key[0])} (game {key[1]}): own sent {'+'.join(so['sent'])} | forced sent {'+'.join(sf['sent'])}; "
              f"holder KOs {sf['kos']} revenge {sf['revenge']} last-alive {sf['last_alive']} fainted {sf['fainted']} turns {sf['turns']}")
            if d:
                P(f"      scorer: own bring {'+'.join(d['own']['members'])} {d['own']['value']:.3f} vs best with holder "
                  f"{'+'.join(d['holder_best']['members'])} {d['holder_best']['value']:.3f} (rank {d['holder_best']['rank']})")
                P("      members: " + "; ".join(f"{n} m {v['matchup']:+.2f} off {v['off']:.2f} dfn {v['dfn']:.2f}" for n, v in d["members"].items()))
    text = "\n".join(lines)
    print(text)
    Path("data/runs/revenge_diag_analyse.txt").write_text(text)


if __name__ == "__main__":
    {"run": run, "analyse": analyse}[sys.argv[1]]()
