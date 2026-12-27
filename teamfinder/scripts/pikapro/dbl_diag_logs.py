"""Diagnosis 2026-12-27: what the net does in its battles against our bot (any python; run from the repo root).

  dbl_diag_logs.py OUT.json ROOMLOG_DIR [ROOMLOG_DIR ...]

Reads the net client's room logs (net user 'pknet...', our bot 'tfbot...'). For both sides in each game it counts: Protect uses (failed consecutive ones,
ones that blocked nothing), damaging moves that hit the mover's own ally, moves into immunity / a Protected target / a missing target, voluntary switches
(a switch before any move of the turn), Mega Evolutions and their turn, which team slots were brought at preview and the lead pair. Results are split by
whether the net won. Definitions are mechanical (from the log only), not a judgement of what the best play was."""
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

SELF_PROTECT = {"Protect", "Detect", "Spiky Shield", "King's Shield", "Baneful Bunker", "Burning Bulwark", "Silk Trap", "Obstruct"}
MEGA_RE = re.compile(r"-Mega(-[XYZ])?$")


def base(name): return MEGA_RE.sub("", name.split(",")[0].strip())


def parse(path):
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    names, team, items, winner = {}, {"p1": [], "p2": []}, {}, None
    for l in lines:
        p = l.split("|")
        if len(p) > 3 and p[1] == "player" and p[3]: names[p[2]] = p[3]
        elif len(p) > 3 and p[1] == "poke": team[p[2]].append(base(p[3]))
        elif len(p) > 2 and p[1] == "win": winner = p[2]
        elif len(p) > 2 and p[1] == "request" and not items:
            try:
                rq = json.loads("|".join(p[2:]))
                if rq.get("teamPreview"): items = {base(x["details"]): x.get("item", "") for x in rq["side"]["pokemon"]}; items["_side"] = rq["side"]["id"]
            except Exception: pass
    if not names: return None
    net_side = next((s for s, n in names.items() if n.startswith("pknet")), None)
    if net_side is None: return None
    out = {s: dict(protect=0, protect_fail=0, protect_blocked_nothing=0, ally_damage_targeted=0, ally_damage_spread=0, immune=0, into_protect=0, notarget=0, miss=0, moves=0,
                   vol_switch=0, mega=[], brought=[], first_ko=0, kos=0) for s in ("p1", "p2")}
    turn, moved, last_move, prot_turn, faints = 0, False, None, {}, []
    for l in lines:
        p = l.split("|")
        if len(p) < 2: continue
        k = p[1]
        if k == "turn": turn = int(p[2]); moved = False; prot_turn = {}
        elif k == "upkeep":
            for (s, idn), act in prot_turn.items():
                if act == "ok": out[s]["protect_blocked_nothing"] += 1
            prot_turn = {}
        elif k == "switch" or k == "drag":
            s = p[2][:2]; sp = base(p[3])
            if sp in team[s] and team[s].index(sp) not in out[s]["brought"]: out[s]["brought"].append(team[s].index(sp))
            if k == "switch" and turn > 0 and not moved and not any(f == turn for f in faints): out[s]["vol_switch"] += 1
        elif k == "faint":
            s = p[2][:2]; o = "p2" if s == "p1" else "p1"; out[o]["kos"] += 1; faints.append(turn)
            if not any(out[x]["first_ko"] for x in out): out[o]["first_ko"] = 1
        elif k == "-mega": out[p[2][:2]]["mega"].append(turn)
        elif k == "move":
            moved = True; s = p[2][:2]; mv = p[3]; tg = p[4] if len(p) > 4 else ""; extra = "".join(p[5:]); out[s]["moves"] += 1; last_move = (s, p[2], mv, tg, extra)
            if mv in SELF_PROTECT: out[s]["protect"] += 1; prot_turn[(s, p[2])] = "ok"
            if "[notarget]" in extra: out[s]["notarget"] += 1
            if "[miss]" in extra: out[s]["miss"] += 1
        elif k == "-fail" and last_move and p[2] == last_move[1] and last_move[2] in SELF_PROTECT:
            s = last_move[0]; out[s]["protect_fail"] += 1; prot_turn.pop((s, last_move[1]), None)
        elif k == "-activate" and len(p) > 3 and "Protect" in p[3] or (k == "-activate" and len(p) > 3 and any(w in p[3] for w in ("Detect", "Spiky Shield", "King's Shield", "Baneful Bunker", "Burning Bulwark", "Silk Trap", "Obstruct"))):
            tg = p[2]; key = (tg[:2], tg)
            if key in prot_turn: prot_turn[key] = "blocked"
            if last_move: out[last_move[0]]["into_protect"] += 1
        elif k == "-immune" and last_move: out[last_move[0]]["immune"] += 1
        elif k == "-damage" and last_move and len(p) > 2 and "[from]" not in "".join(p[4:]):
            s, actor, mv, tg, extra = last_move; v = p[2]
            if v[:2] == s and v != actor:
                (out[s].__setitem__("ally_damage_spread", out[s]["ally_damage_spread"] + 1) if "[spread]" in extra else out[s].__setitem__("ally_damage_targeted", out[s]["ally_damage_targeted"] + 1))
    return dict(net_side=net_side, net_won=(winner == names[net_side]) if winner else None, turns=turn, sides={("net" if s == net_side else "bot"): out[s] for s in out}, team_size=len(team[net_side]),
                net_items={k: v for k, v in items.items() if k != "_side"}, net_team=team[net_side])


def mega_capable(items): return sum(1 for v in items.values() if v and v.lower().endswith(("ite", "itex", "itey", "itez")) and v.lower() != "eviolite")


def main():
    outp = Path(sys.argv[1]); games = []
    for d in sys.argv[2:]:
        for f in sorted(Path(d).glob("*.log")):
            g = parse(f)
            if g and g["net_won"] is not None: g["room"] = f.stem; g["dir"] = str(d); games.append(g)
    agg = {}
    for who in ("net", "bot"):
        for label, sel in (("all", lambda g: True), ("net_won", lambda g: g["net_won"]), ("net_lost", lambda g: not g["net_won"])):
            gs = [g for g in games if sel(g)]
            if not gs: continue
            S = [g["sides"][who] for g in gs]; n = len(gs); fields = ("protect", "protect_fail", "protect_blocked_nothing", "ally_damage_targeted", "ally_damage_spread", "immune", "into_protect", "notarget",
                                                                        "miss", "moves", "vol_switch", "kos")
            row = {f: sum(s[f] for s in S) / n for f in fields}; row["games"] = n; row["turns"] = sum(g["turns"] for g in gs) / n
            row["first_ko_rate"] = sum(s["first_ko"] for s in S) / n
            row["mega_games"] = sum(bool(s["mega"]) for s in S) / n; ms = [s["mega"][0] for s in S if s["mega"]]
            row["mega_first_turn_hist"] = dict(sorted(Counter(min(t, 5) for t in ms).items())); row["multi_mega_games"] = sum(len(s["mega"]) > 1 for s in S) / n
            if who == "net":
                cap = [mega_capable({b: g["net_items"].get(b, "") for b in [g["net_team"][i] for i in g["sides"]["net"]["brought"] if i < len(g["net_team"])]}) for g in gs]
                row["games_with_mega_holder_brought"] = sum(c > 0 for c in cap) / n
                row["mega_holder_brought_but_never_megaed"] = sum(c > 0 and not s["mega"] for c, s in zip(cap, S)) / n
                row["team_has_mega_holder"] = sum(mega_capable(g["net_items"]) > 0 for g in gs) / n
            row["brought_slot_freq"] = [round(sum(i in s["brought"] for s in S) / n, 3) for i in range(6)]
            row["lead_pair_is_slots_0_1"] = sum(set(s["brought"][:2]) == {0, 1} for s in S) / n
            row["brought_exactly_slots_0_3"] = sum(set(s["brought"][:4]) == {0, 1, 2, 3} for s in S) / n
            agg[f"{who}/{label}"] = row
    outp.write_text(json.dumps(dict(n_games=len(games), net_win_rate=sum(g["net_won"] for g in games) / max(1, len(games)), aggregate=agg), indent=1))
    print(json.dumps(dict(n_games=len(games), net_win_rate=sum(g["net_won"] for g in games) / max(1, len(games))), indent=1))
    keys = ["turns", "moves", "protect", "protect_fail", "protect_blocked_nothing", "into_protect", "immune", "ally_damage_targeted", "ally_damage_spread", "notarget", "vol_switch", "kos", "first_ko_rate",
            "mega_games", "lead_pair_is_slots_0_1", "brought_exactly_slots_0_3"]
    print(f"{'per game':26}" + "".join(f"{k[:11]:>12}" for k in keys))
    for name, row in agg.items(): print(f"{name:26}" + "".join(f"{row[k]:12.3f}" for k in keys))
    for name in ("net/all", "net/net_lost", "bot/all"):
        r = agg.get(name)
        if r: print(name, "slot freq", r["brought_slot_freq"], "mega first turn", r["mega_first_turn_hist"], {k: round(r[k], 3) for k in ("games_with_mega_holder_brought", "mega_holder_brought_but_never_megaed", "team_has_mega_holder", "multi_mega_games") if k in r})


if __name__ == "__main__":
    main()
