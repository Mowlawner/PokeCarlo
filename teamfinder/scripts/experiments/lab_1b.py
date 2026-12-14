"""Lab study of "Search No Prior Long/1b" (island 2 + Serperior). Protocol: benchmarks/preregistered/lab_1b_protocol.md

  lab_1b.py score     # lab copy + pkmn M-C pool, strong and greedy opponents (Evaluator, CRN 1)
  lab_1b.py logged    # 60 logged games per lab opponent: free bring vs uniformly random bring, for 1b and Dec 11 Top 1
  lab_1b.py analyse   # tables for the note

Run under `nice -n 19`; 2 concurrent battles everywhere.
"""
from __future__ import annotations

import asyncio, gzip, itertools, json, math, random, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, benchmark, pkmnteams, showdown                    # noqa: E402
from teamfinder.bot.forced import ForcedSearch                                  # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402
from frag_validation import wilson                                              # noqa: E402

OUT = Path("data/runs/lab_1b.json")
LOGS = Path("data/runs/lab_1b_logs.json")
PILOT = "search-d1-allystay"
T1B = "Search No Prior Long/1b Island 2 Top 1 with Serperior for Cryogonal (81.3%, +2.0 paired, CI includes 0)"
DEC11 = "Search No Species Prior/Top 1 (g7-17) (91.0%)"
REAL_1B = {"Charizard Tailwind": 17, "Raichu Salamence": 36, "Archaludon Rain": 36, "Staraptor Raichu": 39,
           "Volcarona Glimmora": 52, "Sand": 51, "Gengar Perish": 62, "Blastoise Salamence": 53, "Golisopod Raichu": 49,
           "Sun TR": 44, "Tailroom": 38, "Snow": 55}
CONC = 2
N = 60


class RandomPreview(ForcedSearch):
    """Uniformly random bring of four and lead pair every game (90 options); normal search-d1-allystay play after preview."""
    rng = random.Random(20261214)
    chosen: dict = {}

    def _preview_choice(self, battle_, bring):
        names = [p.species for p in list(battle_.team.values())[:self.dex.format.team_size]]
        b = self.rng.sample(names, 4)
        self.force = tuple(b)
        self.chosen[battle_.battle_tag] = b
        return super()._preview_choice(battle_, bring)


battle.POLICIES["search-d1-allystay-randprev"] = lambda ctx, seed=None: RandomPreview(
    ctx.dex, ctx.prior, seed=seed, depth=1, ally_cost=True, ally_stay=True)


def team(name):
    return TeamFile.load("my_teams.txt").get(name)


# ---------------------------------------------------------------- 1. score
def score():
    showdown.ensure_server()
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    lab = benchmark.load_pool()[0]
    pk = [t for _, _, t in pkmnteams.held_out("doubles-mc")]
    t = team(T1B)
    for pool_name, opps, games in (("lab", lab, N), ("pkmn-mc", pk, 4)):
        for arm, opp_pol in (("strong", PILOT), ("greedy", "greedy")):
            key = f"{pool_name}|{arm}"
            if key in res:
                continue
            ev = Evaluator(spec, ctx, OpponentPool(opps, seed=0), policy=PILOT, opponent_policy=opp_pol,
                           games_per_opponent=games, concurrency=CONC, cache=cache, crn=1)
            t0 = time.perf_counter()
            ms = ev.evaluate_sync([t])[0].matchups
            res[key] = {"opp": {m.opponent.name: [m.wins, m.games] for m in ms}, "wall": time.perf_counter() - t0}
            w = sum(m.wins for m in ms); n = sum(m.games for m in ms)
            print(f"{key:16} {100 * w / n:5.1f}%  {res[key]['wall']:.0f}s", flush=True)
            OUT.write_text(json.dumps(res))


# ---------------------------------------------------------------- 3/4. logged games
def digest(raw, role, won, chosen=None):
    """Per game: our leads/brought, per-member move counts and KOs, Serperior SpA peak, Rage Fist hits, Stored Power boosts,
    Glaive Rush follow-up damage, KOs on us by each foe species."""
    me = role
    leads, brought, turn = [], [], 0
    moves = Counter()                 # (species, move)
    kos_by_us = Counter(); kos_on_us = Counter()
    boosts = defaultdict(lambda: defaultdict(int))
    spa_peak = 0
    hits_taken = Counter()            # times each of our mons was hit by a move (Rage Fist counter)
    ragefist_hits = []                # hits taken at each Rage Fist
    storedpower_boosts = []           # total positive boosts at each Stored Power
    glaive_turns = []; dmg_by_turn = defaultdict(float)
    hp = {}
    cur_src = None
    last_hitter = {}
    repeat_annihilape = 0; last_ann_move = None

    def sp(ident):
        return ident.split(": ", 1)[-1]
    for parts in raw:
        if len(parts) < 2:
            continue
        k = parts[1]
        if k == "turn":
            turn = int(parts[2]); cur_src = None
        elif k in ("switch", "drag") and len(parts) > 3:
            side = parts[2][:2]; s = parts[3].split(",")[0]
            if side == me:
                if s not in brought:
                    brought.append(s)
                if turn == 0 and k == "switch":
                    leads.append(s)
                boosts[parts[2][:2] + sp(parts[2])].clear()
                if "Annihilape" in s:
                    last_ann_move = None
            if len(parts) > 4 and "/" in parts[4]:
                cur, mx = parts[4].split()[0].split("/")
                hp[parts[2][:2] + sp(parts[2])] = (float(cur), float(re.sub(r"\D", "", mx) or 100))
        elif k == "move" and len(parts) > 3:
            src = parts[2]; mv = parts[3]; cur_src = src
            if src[:2] == me:
                name = sp(src)
                moves[(name, mv)] += 1
                if mv == "Rage Fist":
                    ragefist_hits.append(hits_taken[name])
                if mv == "Stored Power":
                    storedpower_boosts.append(sum(v for v in boosts[me + name].values() if v > 0))
                if mv == "Glaive Rush":
                    glaive_turns.append(turn)
                if name == "Annihilape":
                    if mv == last_ann_move:
                        repeat_annihilape += 1
                    last_ann_move = mv
        elif k == "-damage" and len(parts) > 3:
            tgt = parts[2]
            indirect = any(p.startswith("[from]") for p in parts[4:])
            key = tgt[:2] + sp(tgt)
            if not indirect and cur_src:
                last_hitter[key] = cur_src
                if tgt[:2] == me:
                    hits_taken[sp(tgt)] += 1
            if tgt[:2] == me and "/" in parts[3]:
                cur, mx = parts[3].split()[0].split("/")
                prev = hp.get(key, (float(mx), float(mx)))[0]
                if sp(tgt) == "Baxcalibur":
                    dmg_by_turn[turn] += max(0.0, prev - float(cur)) / max(float(mx), 1)
                hp[key] = (float(cur), float(mx))
            elif tgt[:2] == me and parts[3].startswith("0"):
                hp[key] = (0.0, hp.get(key, (0, 1))[1])
        elif k in ("-boost", "-unboost") and len(parts) > 4:
            who = parts[2]; stat = parts[3]; n = int(parts[4]) * (1 if k == "-boost" else -1)
            boosts[who[:2] + sp(who)][stat] += n
            if who[:2] == me and sp(who) == "Serperior" and stat == "spa":
                spa_peak = max(spa_peak, boosts[who[:2] + sp(who)][stat])
        elif k == "faint" and len(parts) > 2:
            dead = parts[2]; key = dead[:2] + sp(dead)
            killer = last_hitter.get(key)
            if killer:
                if dead[:2] == me and killer[:2] != me:
                    kos_on_us[sp(killer)] += 1
                elif dead[:2] != me and killer[:2] == me:
                    kos_by_us[sp(killer)] += 1
    glaive_next = [dmg_by_turn.get(t + 1, 0.0) for t in glaive_turns]
    return {"won": won, "leads": sorted(leads), "brought": sorted(brought), "chosen": chosen,
            "moves": {f"{a}|{b}": c for (a, b), c in moves.items()}, "kos_by_us": dict(kos_by_us), "kos_on_us": dict(kos_on_us),
            "serperior_spa_peak": spa_peak, "ragefist_hits": ragefist_hits, "storedpower_boosts": storedpower_boosts,
            "glaive_next_dmg": glaive_next, "annihilape_repeats": repeat_annihilape}


async def _logged(spec, ctx, t, opps, policy, opp_policy, seed=5):
    r = battle.MatchRunner(spec.sim_format, battle.make_policy(policy, ctx, seed), battle.make_policy(opp_policy, ctx, seed + 1),
                           concurrency=CONC, validate=False)
    r.player_a.tracking.log = {}
    out = {}
    for o in opps:
        res = await r.play(t, o, N, timeout=120 + 8 * N, crn=1)
        pol = r.player_a.policy
        rows = []
        for g in res.games:
            b = r.player_a.battles[g.battle_tag]
            raw = r.player_a.tracking.log.get(g.battle_tag, [])
            chosen = getattr(pol, "chosen", {}).get(g.battle_tag) if isinstance(pol, RandomPreview) else None
            rows.append(digest(raw, b.player_role, g.winner == "a", chosen))
        out[o.name] = rows
        print(f"  {t.name[:30]:30} {policy:30} {o.name:20} {sum(x['won'] for x in rows)}/{len(rows)}", flush=True)
    return out


def logged():
    showdown.ensure_server()
    res = json.loads(LOGS.read_text()) if LOGS.exists() else {}
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    lab = benchmark.load_pool()[0]
    for tn, tag in ((T1B, "1b"), (DEC11, "dec11")):
        for arm, pol in (("free", PILOT), ("random", "search-d1-allystay-randprev")):
            key = f"{tag}|{arm}"
            if key in res:
                continue
            res[key] = asyncio.run(_logged(spec, ctx, team(tn), lab, pol, PILOT))
            LOGS.write_text(json.dumps(res))


# ---------------------------------------------------------------- analysis
def rate(opp):
    w = sum(v[0] for v in opp.values()); n = sum(v[1] for v in opp.values())
    return 100 * w / n, *wilson(w, n)


def spearman(a, b):
    def rk(x):
        o = sorted(range(len(x)), key=lambda i: x[i]); r = [0.0] * len(x); i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and x[o[j + 1]] == x[o[i]]:
                j += 1
            for m in range(i, j + 1):
                r[o[m]] = (i + j) / 2
            i = j + 1
        return r
    ra, rb = rk(a), rk(b); ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return num / den if den else float("nan")


def paired(a, b):
    d = [x - y for x, y in zip(a, b)]; n = len(d); m = sum(d) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1)); h = 1.96 * sd / math.sqrt(n)
    return m, m - h, m + h


def analyse():
    res = json.loads(OUT.read_text())
    lab_names = list(REAL_1B)
    print("== 1. score")
    for k in ("lab|strong", "lab|greedy", "pkmn-mc|strong", "pkmn-mc|greedy"):
        r = rate(res[k]["opp"]); print(f"  {k:16} {r[0]:5.1f} [{r[1]:.1f}, {r[2]:.1f}]")
    print("  real lab        44.3")
    labs = res["lab|strong"]["opp"]; labg = res["lab|greedy"]["opp"]
    copy = [100 * labs[o][0] / labs[o][1] for o in lab_names]; real = [REAL_1B[o] for o in lab_names]
    print("\n  per matchup: opponent | real | copy strong | copy greedy | strong - real")
    for o, c, r in zip(lab_names, copy, real):
        print(f"  {o:20} {r:4} {c:6.1f} {100 * labg[o][0] / labg[o][1]:6.1f} {c - r:+6.1f}")
    print(f"  MAE {sum(abs(c - r) for c, r in zip(copy, real)) / 12:.1f}  bias {sum(c - r for c, r in zip(copy, real)) / 12:+.1f}  "
          f"spearman {spearman(copy, real):+.2f}")

    # Dec 11 Top 1 and the other lab-reference teams, from the strong re-score
    old = json.loads(gzip.open("results/data/2026-12-13/strong-rescore.json.gz").read())
    labres = json.loads(Path("benchmarks/battle_lab_results.json").read_text())
    print("\n== 2. predicted vs real, five teams (pkmn M-C / lab copy, strong / greedy)")
    greedy_old = json.loads(gzip.open("results/data/2026-12-13/pkmn-rescore.json.gz").read())
    refs = {DEC11: 66.9, "Search/Top 1": 30.9, "Lead/Anti25 Top 2 Repaired": 45.3, "Lead/Top 7 Glimmora": 61.0}
    rows = {}
    for tn, real_ in refs.items():
        rows[tn] = (rate(old[f"pkmn-mc|{tn}"]["opp"])[0], rate(old[f"lab|{tn}"]["opp"])[0],
                    rate(greedy_old[f"pkmn-mc|{tn}"]["opp"])[0], rate(greedy_old[f"lab|{tn}"]["opp"])[0], real_)
    rows["1b"] = (rate(res["pkmn-mc|strong"]["opp"])[0], rate(res["lab|strong"]["opp"])[0],
                  rate(res["pkmn-mc|greedy"]["opp"])[0], rate(res["lab|greedy"]["opp"])[0], 44.3)
    for label, sel in (("four teams", [t for t in rows if t != "1b"]), ("five teams (+1b)", list(rows))):
        print(f"  {label}:")
        real_v = [rows[t][4] for t in sel]
        for name, i in (("pkmn M-C strong", 0), ("lab copy strong", 1), ("pkmn M-C greedy", 2), ("lab copy greedy", 3)):
            v = [rows[t][i] for t in sel]
            print(f"    {name:16} MAE {sum(abs(x - y) for x, y in zip(v, real_v)) / len(v):5.1f}  "
                  f"bias {sum(x - y for x, y in zip(v, real_v)) / len(v):+5.1f}  spearman {spearman(v, real_v):+.2f}  "
                  f"values {[round(x, 1) for x in v]}")
    print(f"  real {[rows[t][4] for t in rows]}")
    # per-team gap, strong lab copy
    print("\n  gap (lab copy strong - real) per team: " + ", ".join(f"{t.split('/')[-1][:14]} {rows[t][1] - rows[t][4]:+.1f}" for t in rows))
    # Dec 11 per matchup where real is known
    d11 = {"Sand": 100 * 5 / 30, "Blastoise Salamence": 100 * 13 / 30, "Volcarona Glimmora": 100.0, "Sun TR": 100 * 26 / 30,
           "Golisopod Raichu": 100 * 25 / 30}       # results/2026-12-11-real-lab-no-prior.md (30 games per cell)
    dl = old[f"lab|{DEC11}"]["opp"]
    print("  Dec 11 Top 1 per matchup, real / copy strong / gap: " + ", ".join(
        f"{o} {r:.0f}/{100 * dl[o][0] / dl[o][1]:.0f}/{100 * dl[o][0] / dl[o][1] - r:+.0f}" for o, r in d11.items()))
    print("  1b on the same five: " + ", ".join(f"{o} {REAL_1B[o]}/{100 * labs[o][0] / labs[o][1]:.0f}/"
                                                f"{100 * labs[o][0] / labs[o][1] - REAL_1B[o]:+.0f}" for o in d11))

    if not LOGS.exists():
        return
    L = json.loads(LOGS.read_text())
    print("\n== 3. diagnostic (1b, free bring, strong opponents, 60 games per opponent)")
    games = [g for rows_ in L["1b|free"].values() for g in rows_]
    n = len(games)
    br = Counter(s for g in games for s in g["brought"]); ld = Counter(s for g in games for s in g["leads"])
    print(f"  {n} games, won {sum(g['won'] for g in games)} ({100 * sum(g['won'] for g in games) / n:.1f}%)")
    print("  brought (seen on field) / led: " + ", ".join(f"{s} {br[s]}/{ld[s]}" for s in sorted(br, key=lambda s: -br[s])))
    mv = Counter()
    for g in games:
        for k2, c in g["moves"].items():
            mv[k2] += c
    for mon in ("Serperior", "Annihilape", "Slowbro", "Baxcalibur", "Milotic", "Ceruledge"):
        print(f"  {mon:10} moves: " + ", ".join(f"{k2.split('|')[1]} {c}" for k2, c in mv.most_common() if k2.startswith(mon)))
    kb = Counter(); ko = Counter()
    for g in games:
        kb.update(g["kos_by_us"]); ko.update(g["kos_on_us"])
    print("  KOs by our members: " + ", ".join(f"{k2} {c}" for k2, c in kb.most_common()))
    print("  KOs on us by foe species (per 100 games of that opponent's team is in the per-opponent table): "
          + ", ".join(f"{k2} {c}" for k2, c in ko.most_common(8)))
    for o in ("Charizard Tailwind", "Archaludon Rain", "Sun TR"):
        rows_ = L["1b|free"][o]
        c = sum(g["kos_on_us"].get("Charizard", 0) for g in rows_)
        allk = Counter(); [allk.update(g["kos_on_us"]) for g in rows_]
        print(f"  vs {o}: Charizard KOs {c} in {len(rows_)} games ({100 * c / len(rows_):.0f} per 100); all KOs on us by species: "
              + ", ".join(f"{k2} {v}" for k2, v in allk.most_common(4)))
    print("  real lab: Charizard 203 KOs per 100 games (Charizard Tailwind)")
    ls = [g for g in games if any(k2 == "Serperior|Leaf Storm" for k2 in g["moves"])]
    print(f"  games with a Serperior Leaf Storm: {len(ls)}, won {sum(g['won'] for g in ls)} (real lab 2-30); "
          f"Serperior led {ld['Serperior']} of {n}; SpA peak in those games: {Counter(g['serperior_spa_peak'] for g in ls)}")
    rf = [h for g in games for h in g["ragefist_hits"]]
    print(f"  Rage Fist uses {len(rf)}; hits taken before each (power 50 + 50 per hit, max 350): {Counter(rf)}; "
          f"Annihilape same-move repeats {sum(g['annihilape_repeats'] for g in games)}")
    spb = [h for g in games for h in g["storedpower_boosts"]]
    print(f"  Stored Power uses {len(spb)}; positive boosts at use: {Counter(spb)}")
    gr = [h for g in games for h in g["glaive_next_dmg"]]
    print(f"  Glaive Rush uses {len(gr)}; Baxcalibur damage taken the next turn (share of max HP): "
          f"mean {sum(gr) / max(len(gr), 1):.2f}, >= 50% in {sum(1 for x in gr if x >= 0.5)}")

    print("\n== 4. random bring (lab copy, strong, CRN 1, 60 per opponent)")
    out = {}
    for tag in ("1b", "dec11"):
        f = [100 * sum(g["won"] for g in L[f"{tag}|free"][o]) / len(L[f"{tag}|free"][o]) for o in lab_names]
        r = [100 * sum(g["won"] for g in L[f"{tag}|random"][o]) / len(L[f"{tag}|random"][o]) for o in lab_names]
        m, lo, hi = paired(f, r)
        out[tag] = (f, r)
        print(f"  {tag:6} free {sum(f) / 12:5.1f}  random {sum(r) / 12:5.1f}  free - random {m:+.1f} [{lo:+.1f}, {hi:+.1f}]")
    f1, r1 = out["1b"]; f2, r2 = out["dec11"]
    drop1 = [a - b for a, b in zip(f1, r1)]; drop2 = [a - b for a, b in zip(f2, r2)]
    m, lo, hi = paired(drop1, drop2)
    gap = sum(f1) / 12 - 44.3
    print(f"  1b gap (free copy - real) {gap:+.1f}; drop/gap {(sum(drop1) / 12) / gap:.0%}; "
          f"1b drop - Dec 11 drop {m:+.1f} [{lo:+.1f}, {hi:+.1f}]")
    print("  per opponent (real | 1b free | 1b random | Dec11 free | Dec11 random): ")
    for i, o in enumerate(lab_names):
        print(f"    {o:20} {REAL_1B[o]:4} {f1[i]:6.1f} {r1[i]:6.1f} {f2[i]:6.1f} {r2[i]:6.1f}")
    rg = [g for rows_ in L["1b|random"].values() for g in rows_]
    idn = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
    for g in rg:
        g["chosen"] = [idn(c) for c in g["chosen"]] if g["chosen"] else None
    for mon in ("serperior", "slowbrogalar"):
        inb = [g for g in rg if g["chosen"] and mon in g["chosen"]]
        led = [g for g in rg if g["chosen"] and mon in g["chosen"][:2]]
        out_ = [g for g in rg if g["chosen"] and mon not in g["chosen"]]
        if inb:
            print(f"  random arm, {mon}: brought {len(inb)} games won {100 * sum(g['won'] for g in inb) / len(inb):.1f}%, "
                  f"led {len(led)} won {100 * sum(g['won'] for g in led) / max(len(led), 1):.1f}%, "
                  f"not brought {len(out_)} won {100 * sum(g['won'] for g in out_) / max(len(out_), 1):.1f}%")
    both = [g for g in rg if g["chosen"] and {"serperior", "slowbrogalar"} <= set(g["chosen"])]
    none_ = [g for g in rg if g["chosen"] and not ({"serperior", "slowbrogalar"} & set(g["chosen"]))]
    print(f"  random arm: both fillers brought {len(both)} won {100 * sum(g['won'] for g in both) / max(len(both), 1):.1f}%; "
          f"neither {len(none_)} won {100 * sum(g['won'] for g in none_) / max(len(none_), 1):.1f}%")


if __name__ == "__main__":
    {"score": score, "logged": logged, "analyse": analyse}[sys.argv[1]]()
