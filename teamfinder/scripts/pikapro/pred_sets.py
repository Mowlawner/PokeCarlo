"""Real-winner prediction test, step 1: downloaded Reg M-D Bo3 games -> the analysed sets (rules: results/2027-01-02-pikapro-real-winner-prediction-prereg.md). pikapro venv.

    pred_sets.py build --sets-dir DIR/sets --out OUT.json [--engine-check]       regroup games by set id, filter, cap, orient, fill the sheets into pastes
    pred_sets.py build --single-game-dir DIR/replays --limit N --out OUT.json    PIPELINE CHECK ONLY: every old replay is treated as a one-game set (these games were trained on: no conclusions)

A set record: id, window, X, Y (player names; X = players[hash(id) % 2]), rx, ry (ratings or null), x_won (1/0), n_games, paste_x, paste_y (sheets filled the same way for every pilot), roster_x, roster_y.
"""
import argparse, hashlib, json, random, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEX = json.loads(next((ROOT / "data" / "cache").glob("dex-gen9championsvgc2026regmd-*.json")).read_text(encoding="utf-8"))
tid = lambda s: re.sub(r"[^a-z0-9]", "", str(s).lower())
STATS = [("hp", "HP"), ("atk", "Atk"), ("def", "Def"), ("spa", "SpA"), ("spd", "SpD"), ("spe", "Spe")]


def name_of(kind, raw):
    e = DEX[kind].get(tid(raw)); return e["name"] if e else None


def fill_points(species_id, nature):
    """the filling rule of the pre-registration (same as human_convert.estimate_stats)"""
    b = DEX["species"][species_id]["baseStats"]; nat = DEX["natures"].get(tid(nature), {}); plus, minus = nat.get("plus"), nat.get("minus")
    off = plus if plus in ("atk", "spa") else (("spa" if minus == "atk" else "atk") if minus in ("atk", "spa") else ("atk" if b["atk"] >= b["spa"] else "spa"))
    spe = 32 if plus == "spe" else (0 if minus == "spe" else 14); rest = 66 - 32 - spe; hp = min(32, rest); de = rest - hp
    pts = {"hp": hp, "atk": 0, "def": de, "spa": 0, "spd": 0, "spe": spe}; pts[off] = 32; return pts


def parse_showteam(line):
    out = []
    for m in "|".join(line.split("|")[3:]).split("]"):
        f = m.split("|")
        if len(f) < 5: continue
        out.append(dict(species=f[1] or f[0], item=f[2], ability=f[3], moves=[x for x in f[4].split(",") if x], nature=f[5] if len(f) > 5 else "", gender=f[7] if len(f) > 7 else ""))
    return out


def paste_of(team):
    """Showdown paste of a sheet, or None when a name is unknown to the dex"""
    blocks = []
    for t in team:
        sp = DEX["species"].get(tid(t["species"]))
        if not sp: return None
        item = name_of("items", t["item"]) if t["item"] else ""; ab = name_of("abilities", t["ability"]); mv = [name_of("moves", m) for m in t["moves"]]
        if (t["item"] and not item) or not ab or any(m is None for m in mv): return None
        pts = fill_points(tid(t["species"]), t["nature"]); ev = " / ".join(f"{pts[k]} {lab}" for k, lab in STATS if pts[k]); g = f" ({t['gender']})" if t["gender"] in ("M", "F") else ""
        nat = (t["nature"] or "Hardy") + " Nature"
        blocks.append(f"{sp['name']}{g}" + (f" @ {item}" if item else "") + f"\nAbility: {ab}\nLevel: 50\nEVs: {ev}\n{nat}\n" + "\n".join("- " + m for m in mv))
    return "\n\n".join(blocks) + "\n"


def read_game(log):
    """players {p1: (name, rating|None)}, sheets {p1: team}, winner name, last turn, set id + game number"""
    pl, sheets, win, turn, sid, gn = {}, {}, None, 0, None, None
    for l in log.split("\n"):
        q = l.split("|")
        if len(q) > 3 and q[1] == "player" and q[3]: pl[q[2]] = (q[3], int(q[5]) if len(q) > 5 and q[5].isdigit() else None)
        elif len(q) > 2 and q[1] == "showteam": sheets[q[2]] = parse_showteam(l)
        elif len(q) > 2 and q[1] == "win": win = q[2]
        elif len(q) > 2 and q[1] == "turn" and q[2].isdigit(): turn = max(turn, int(q[2]))
        elif q[1:2] == ["uhtml"] and "bestof" in l:
            m = re.search(r"Game (\d)(?:</strong>)? of <a href=\"/game-bestof3-([^\"]+)\"", l)
            if m: gn, sid = int(m.group(1)), m.group(2)
    return dict(players=pl, sheets=sheets, winner=win, turn=turn, sid=sid, gn=gn)


def sets_from_dir(d):
    games = {}
    for f in sorted(Path(d).glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8")); win = j.get("window", "new")
        for g in j.get("games", []):
            r = read_game(g["log"]); r["id"] = g["id"]; r["window"] = win; games.setdefault(r["sid"] or g["id"], []).append(r)
    out, drop = [], {}
    for sid, gs in games.items():
        gs.sort(key=lambda r: r["gn"] or 0)
        if [r["gn"] for r in gs] != list(range(1, len(gs) + 1)) or len(gs) < 2: drop["incomplete (missing games)"] = drop.get("incomplete (missing games)", 0) + 1; continue
        names = sorted({n for r in gs for n, _ in r["players"].values()})
        wins = {n: sum(r["winner"] == n for r in gs) for n in names}
        if len(names) != 2 or max(wins.values()) != 2 or (len(gs) == 2 and min(wins.values()) != 0): drop["incomplete (no 2 wins)"] = drop.get("incomplete (no 2 wins)", 0) + 1; continue
        out.append(dict(id=sid, window=gs[0]["window"], names=names, wins=wins, games=gs))
    return out, drop


def sets_from_single(d, limit):
    out = []
    for f in sorted(Path(d).glob("*.json"))[:limit]:
        j = json.loads(f.read_text(encoding="utf-8"))
        if j.get("missing"): continue
        r = read_game(j["log"]); r["id"] = j["id"]; r["gn"] = 1
        if len(r["players"]) != 2: continue
        names = sorted(n for n, _ in r["players"].values()); out.append(dict(id=j["id"], window="old-pipeline", names=names, wins={n: int(r["winner"] == n) for n in names}, games=[r]))
    return out, {}


def build(raw, drop, caps=True, engine_check=False, seed=1, roster_cap=3):
    recs = []
    for s in raw:
        gs = s["games"]; a, b = s["names"]; h = int(hashlib.sha1(s["id"].encode()).hexdigest(), 16) % 2; X, Y = (a, b) if h == 0 else (b, a)
        if any(r["turn"] < 3 for r in gs): drop["forfeit/disconnect before turn 3"] = drop.get("forfeit/disconnect before turn 3", 0) + 1; continue
        r0 = gs[0]; side = {n: p for p, (n, _) in r0["players"].items()}
        if len(r0["sheets"]) != 2 or any(len(t) != 6 for t in r0["sheets"].values()): drop["no open team sheet"] = drop.get("no open team sheet", 0) + 1; continue
        tx, ty = r0["sheets"][side[X]], r0["sheets"][side[Y]]; rx, ry = sorted(t["species"] for t in tx), sorted(t["species"] for t in ty)
        if rx == ry: drop["mirror"] = drop.get("mirror", 0) + 1; continue
        px, py = paste_of(tx), paste_of(ty)
        if not px or not py: drop["name unknown to the dex"] = drop.get("name unknown to the dex", 0) + 1; continue
        rat = {n: [v for r in gs for p, (nn, v) in r["players"].items() if nn == n and v] for n in (X, Y)}
        mean = lambda v: sum(v) / len(v) if v else None
        recs.append(dict(id=s["id"], window=s["window"], X=X, Y=Y, rx=mean(rat[X]), ry=mean(rat[Y]), x_won=int(s["wins"][X] > s["wins"][Y]), n_games=len(gs), paste_x=px, paste_y=py, roster_x=rx, roster_y=ry))
    recs.sort(key=lambda r: hashlib.sha1((str(seed) + r["id"]).encode()).hexdigest())          # the fixed random order: every cap and every prefix uses it
    if engine_check:
        import pikapro
        ok = []
        for r in recs:
            try: pikapro.Battle("gen9championsvgc2026regmd", [r["paste_x"], r["paste_y"]], 1, log=True); ok.append(r)
            except Exception: drop["engine cannot build a team"] = drop.get("engine cannot build a team", 0) + 1
        recs = ok
    if caps:
        kept, pairs, per_p, per_r = [], set(), {}, {}
        for r in recs:
            pk = tuple(sorted((r["X"], r["Y"]))); rk = (tuple(r["roster_x"]), tuple(r["roster_y"]))
            if pk in pairs: drop["repeat of the same two players"] = drop.get("repeat of the same two players", 0) + 1; continue
            if per_p.get(r["X"], 0) >= 3 or per_p.get(r["Y"], 0) >= 3: drop["player cap (3)"] = drop.get("player cap (3)", 0) + 1; continue
            if per_r.get(rk[0], 0) >= roster_cap or per_r.get(rk[1], 0) >= roster_cap: drop[f"roster cap ({roster_cap})"] = drop.get(f"roster cap ({roster_cap})", 0) + 1; continue
            pairs.add(pk); per_p[r["X"]] = per_p.get(r["X"], 0) + 1; per_p[r["Y"]] = per_p.get(r["Y"], 0) + 1; per_r[rk[0]] = per_r.get(rk[0], 0) + 1; per_r[rk[1]] = per_r.get(rk[1], 0) + 1; kept.append(r)
        recs = kept
    return recs, drop


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["build"]); ap.add_argument("--sets-dir"); ap.add_argument("--single-game-dir"); ap.add_argument("--limit", type=int, default=10 ** 9)
    ap.add_argument("--out", required=True); ap.add_argument("--engine-check", action="store_true"); ap.add_argument("--roster-cap", type=int, default=3); a = ap.parse_args()
    raw, drop = sets_from_single(a.single_game_dir, a.limit) if a.single_game_dir else sets_from_dir(a.sets_dir)
    recs, drop = build(raw, drop, engine_check=a.engine_check, roster_cap=a.roster_cap)
    rated = [r for r in recs if r["rx"] and r["ry"]]
    Path(a.out).write_text(json.dumps(dict(sets=recs, summary=dict(raw_sets=len(raw), kept=len(recs), rated_both=len(rated), new_window=sum(r["window"] == "new" for r in recs), dropped=drop)), indent=1))
    print(json.dumps(dict(raw_sets=len(raw), kept=len(recs), rated_both=len(rated), new_window=sum(r["window"] == "new" for r in recs), dropped=drop)))


if __name__ == "__main__":
    main()
