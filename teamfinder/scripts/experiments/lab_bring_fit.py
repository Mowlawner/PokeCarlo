"""Fit the lab-like bring model (teamfinder/bot/labbring.py) on the real lab reports. Protocol:
benchmarks/preregistered/bring_robust_validation.md.

  lab_bring_fit.py dump    # our scorer's 15 bring / 90 lead values per (team, lab opponent), new code, strong pilot
  lab_bring_fit.py fit     # maximum likelihood on the Anti25 / Glimmora reports, leave-one-team-out, checks on 1b / Island 4
"""
from __future__ import annotations

import asyncio, itertools, json, math, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, benchmark, showdown                              # noqa: E402
from teamfinder.bot import labbring                                             # noqa: E402
from teamfinder.bot.lablineup import _match, _same                              # noqa: E402
from teamfinder.bot.search import SearchPolicy                                  # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool                         # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.labreport import parse_file                                     # noqa: E402
from teamfinder.teams import TeamFile                                           # noqa: E402

OUT = Path("data/runs/lab_bring_tables.json")
FIT = Path("data/runs/lab_bring_fit.json")
TEAMS = {"dec11": "Search No Species Prior/Top 1 (g7-17) (91.0%)",
         "top1": "Search/Top 1",
         "anti25": "Lead/Anti25 Top 2 Repaired",
         "glimmora": "Lead/Top 7 Glimmora",
         "1b": "Search No Prior Long/1b Island 2 Top 1 with Serperior for Cryogonal (81.3%, +2.0 paired, CI includes 0)",
         "island4": "Search No Prior Long/2 Island 4 Top 1 (g27-40) Mega Salamence Snorlax Sylveon (79.0%)"}
REPORTS = {"anti25": "benchmarks/lab_reports/anti25-top2-repaired.md", "glimmora": "benchmarks/lab_reports/top7-glimmora.md"}
GRID = [0, 0.5, 1, 2, 3, 5, 8, 12, 20]
TABLES: dict = {}


class Dump(SearchPolicy):
    key = None

    def _preview_choice(self, battle_, bring):
        order = super()._preview_choice(battle_, bring)
        subs, sv, leads = labbring.option_table(self.last_preview, bring)
        TABLES[self.key] = {"names": self.last_preview["names"], "foes": self.last_preview["foes"],
                            "subs": [list(s) for s in subs], "sv": sv,
                            "leads": [[[list(pr), v] for pr, v in ls] for ls in leads], "pick": [i - 1 for i in order]}
        return order


async def _dump():
    battle.POLICIES["search-d1-allystay-dump"] = lambda ctx, seed=None: Dump(ctx.dex, ctx.prior, seed=seed, depth=1,
                                                                              ally_cost=True, ally_stay=True)
    spec = get_format("doubles-mc"); ctx = battle.policy_context(spec)
    tf = TeamFile.load("my_teams.txt"); opps = benchmark.load_pool()[0]
    ev = Evaluator(spec, ctx, OpponentPool([], 0), policy="search-d1-allystay-dump", opponent_policy="search-d1-allystay",
                   games_per_opponent=1, concurrency=1, crn=1)
    runner = await ev._get_runner()
    pol = runner.player_a.policy
    for tag, tn in TEAMS.items():
        for o in opps:
            pol.key = f"{tag}||{o.name}"
            await runner.play(tf.get(tn), o, 1, timeout=180, crn=1)
        print(tag, "done", flush=True)


def dump():
    showdown.ensure_server()
    asyncio.run(_dump())
    OUT.write_text(json.dumps(TABLES))
    print(len(TABLES), "tables")


# ------------------------------------------------------------------------------------------------ fit
def _dist(t, bb, bl):
    subs = [tuple(s) for s in t["subs"]]
    leads = [[(tuple(pr), v) for pr, v in ls] for ls in t["leads"]]
    return labbring.distribution(subs, t["sv"], leads, bb, bl)


def _argmax_marg(t):
    n = len(t["names"]); pick = t["pick"]
    return [1.0 if i in pick[:4] else 0.0 for i in range(n)], [1.0 if i in pick[:2] else 0.0 for i in range(n)]


def observed():
    """{(team tag, lab opponent name): {"n": games, "b": [brought per our member], "l": [led ...]}} from the reports,
    in the dumped tables' member order."""
    tables = json.loads(OUT.read_text())
    opps = benchmark.load_pool()[0]
    out = {}
    for tag, path in REPORTS.items():
        rep = parse_file(path)
        for oname, d in rep["opponents"].items():
            pool = next((o for o in opps if _match(d["roster"], [s.species for s in o.sets]) is not None), None)
            if pool is None:
                print("  no lab-pool team for", oname); continue
            t = tables[f"{tag}||{pool.name}"]
            n = max(v["n"] for v in d["ours"].values())
            b, ld = [], []
            for sp in t["names"]:
                hit = next((v for k, v in d["ours"].items() if _same(k, sp)), {"brought": 0, "led": 0})
                b.append(hit["brought"]); ld.append(hit["led"])
            out[(tag, pool.name)] = {"n": n, "b": b, "l": ld}
    return tables, out


def loglik(p_b, p_l, obs, floor=1e-4):
    ll = 0.0
    for ps, ks in ((p_b, obs["b"]), (p_l, obs["l"])):
        for p, k in zip(ps, ks):
            p = min(1 - floor, max(floor, p))
            ll += k * math.log(p) + (obs["n"] - k) * math.log(1 - p)
    return ll


def total_ll(tables, obs, keys, bb, bl):
    s = 0.0
    for k in keys:
        t = tables[f"{k[0]}||{k[1]}"]
        b, ld = labbring.marginals(_dist(t, bb, bl), len(t["names"]))
        s += loglik(b, ld, obs[k])
    return s


def mae(tables, obs, keys, marg):
    err, n = 0.0, 0
    for k in keys:
        t = tables[f"{k[0]}||{k[1]}"]
        b, ld = marg(t)
        for ps, ks in ((b, obs[k]["b"]), (ld, obs[k]["l"])):
            err += sum(abs(100 * p - 100 * c / obs[k]["n"]) for p, c in zip(ps, ks)); n += len(ps)
    return err / n


def fit_on(tables, obs, keys):
    return max(((bb, bl) for bb in GRID for bl in GRID), key=lambda g: total_ll(tables, obs, keys, *g))


def fit():
    tables, obs = observed()
    keys = list(obs)
    by_team = {t: [k for k in keys if k[0] == t] for t in REPORTS}
    print(f"{len(keys)} report matchups")
    res = {"loto": {}}
    oos_ok = []
    for held in REPORTS:
        train = [k for k in keys if k[0] != held]; test = by_team[held]
        g = fit_on(tables, obs, train)
        ll_m = total_ll(tables, obs, test, *g); ll_u = total_ll(tables, obs, test, 0, 0)
        ll_a = sum(loglik(*[[min(0.98, max(0.02, p)) for p in ps] for ps in _argmax_marg(tables[f"{k[0]}||{k[1]}"])], obs[k])
                   for k in test)
        m_m = mae(tables, obs, test, lambda t: labbring.marginals(_dist(t, *g), len(t["names"])))
        m_u = mae(tables, obs, test, lambda t: labbring.marginals(_dist(t, 0, 0), len(t["names"])))
        m_a = mae(tables, obs, test, _argmax_marg)
        oos_ok.append(ll_m > ll_u)
        res["loto"][held] = {"beta": g, "ll_model": ll_m, "ll_uniform": ll_u, "ll_argmax": ll_a,
                             "mae_model": m_m, "mae_uniform": m_u, "mae_argmax": m_a}
        print(f"  held out {held:9}: fitted (β_b, β_l) = {g}; test log-lik model {ll_m:.0f}, uniform {ll_u:.0f}, "
              f"our argmax {ll_a:.0f}; MAE of brought/led rates (points) model {m_m:.1f}, uniform {m_u:.1f}, argmax {m_a:.1f}")
    g_all = fit_on(tables, obs, keys)
    final = g_all if all(oos_ok) else (0, 0)
    res.update({"beta_all": g_all, "beta_final": final, "fallback_uniform": not all(oos_ok)})
    print(f"  fit on both: {g_all}; final (protocol fallback applied): {final}")
    print("  log-lik surface on both teams (rows β_b, cols β_l):")
    print("        " + " ".join(f"{bl:>7}" for bl in GRID))
    for bb in GRID:
        print(f"  {bb:>5} " + " ".join(f"{total_ll(tables, obs, keys, bb, bl):7.0f}" for bl in GRID))
    # checks: Island 4 Sylveon brought, 1b Serperior led, under the final model vs our argmax
    for tag, sp, kind, real in (("island4", "Sylveon", "b", 0.0), ("1b", "Serperior", "l", 50.0)):
        rows = [v for k, v in tables.items() if k.startswith(tag + "||")]
        i = next(j for j, nm in enumerate(rows[0]["names"]) if _same(sp, nm))
        pm = sum(labbring.marginals(_dist(t, *final), len(t["names"]))[0 if kind == "b" else 1][i] for t in rows) / len(rows)
        pa = sum(_argmax_marg(t)[0 if kind == "b" else 1][i] for t in rows) / len(rows)
        print(f"  check {tag} {sp} {'brought' if kind == 'b' else 'led'}: model {100 * pm:.1f}%, our argmax {100 * pa:.1f}%, lab {real:.0f}%")
        res[f"check_{tag}"] = {"model": pm, "argmax": pa, "lab": real}
    # per-team bring rates under the final model vs argmax vs lab (report teams)
    for tag in REPORTS:
        names = tables[f"{by_team[tag][0][0]}||{by_team[tag][0][1]}"]["names"]
        print(f"  {tag}: member brought% model / argmax / lab (mean over its 12 matchups)")
        for i, nm in enumerate(names):
            pm = sum(labbring.marginals(_dist(tables[f"{k[0]}||{k[1]}"], *final), len(names))[0][i] for k in by_team[tag]) / 12
            pa = sum(_argmax_marg(tables[f"{k[0]}||{k[1]}"])[0][i] for k in by_team[tag]) / 12
            pl = sum(obs[k]["b"][i] / obs[k]["n"] for k in by_team[tag]) / 12
            print(f"    {nm:16} {100 * pm:5.1f} {100 * pa:5.1f} {100 * pl:5.1f}")
    FIT.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    {"dump": dump, "fit": fit}[sys.argv[1]]()
