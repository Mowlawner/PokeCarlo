"""Held-out scoring for the 2026-12-25 Reg M-D singles no-prior study (results/2026-12-25-singles-md-noprior.md).

  noprior_judge.py eval GAMES TEAM [TEAM ...]     # TEAM = name in my_teams.txt or a .txt paste; held-out 184 opponents
  noprior_judge.py table BASE REF TEAM [...]      # win rates, paired differences vs BASE and REF, worst matchups, bring rates
  noprior_judge.py h2h GAMES BASE TEAM [...]      # head to head vs BASE (information only)
  noprior_judge.py eval-random GAMES TEAM [...]   # the same games with a uniform random bring of 3 and lead (addendum 2.3)
  noprior_judge.py report BASE REF TEAM [...]     # the full addendum-2 report: both bars, generated/real split, bot/random bring

Held-out = benchmarks/singles_md_usage.json "held_out" (150 usage-built teams) + the 34 real pkmn/teams singles teams.
Our pilot and the opponents': search-d1-allystay (current singles defaults: flat scorer, choice_lock on, revenge 0).
CRN 1 with shared seeds: game k against opponent o has the same battle seed for every team of ours. 2 concurrent battles;
run under nice -n 19.
"""
from __future__ import annotations

import asyncio, hashlib, json, math, os, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
from teamfinder import battle, showdown                                         # noqa: E402
from teamfinder.dex import to_id                                                # noqa: E402
from teamfinder.evaluate import Evaluator, OpponentPool, ResultCache            # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile, parse_team                               # noqa: E402
from md_opponents import heldout_all                                            # noqa: E402

DIR = Path(os.environ.get("NOPRIOR_JUDGE_DIR", "data/runs/noprior/judge"))   # separate dir = separate cache (bot changes)
PILOT = os.environ.get("NOPRIOR_JUDGE_PILOT", "search-d1-allystay")   # both sides
RANDOM = "search-d1-allystay+lab100b0"       # uniform random bring of 3 and lead; opponents keep PILOT
M_FINALISTS = 12                             # Bonferroni divisor fixed by the protocol
T975 = {33: 2.035, 183: 1.973}


def wilson(w, n, z=1.96):
    if n == 0:
        return 0, 0, 0
    p = w / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * p, 100 * (c - h), 100 * (c + h)


def t_quantile(df, q=0.975):
    """Student t quantile (Cornish-Fisher expansion; accurate to ~1e-3 for df >= 5)."""
    from statistics import NormalDist
    z = NormalDist().inv_cdf(q)
    g1 = (z ** 3 + z) / 4; g2 = (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96; g3 = (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / 384
    return z + g1 / df + g2 / df ** 2 + g3 / df ** 3


def get_team(name: str):
    if name.endswith(".txt"):
        return parse_team(Path(name).read_text(), name=Path(name).stem, format="gen9championsbssregmd", scale="sp")
    return TeamFile.load("my_teams.txt").get(name)


def slug(name: str) -> str:
    return hashlib.sha1(name.encode()).hexdigest()[:10]


def evaluate(team, games: int, opps, out: Path, policy: str = PILOT, opp_policy: str = PILOT):
    async def go():
        ev = Evaluator(get_format("singles-md"), battle.policy_context(get_format("singles-md")), OpponentPool(opps, seed=0),
                       policy=policy, opponent_policy=opp_policy, games_per_opponent=games, concurrency=2,
                       cache=ResultCache(DIR / "judge.sqlite"), crn=1, crn_shared=True)
        runner = await ev._get_runner()
        tr = runner.player_a.tracking
        before = set(tr.played)
        r = await ev.evaluate(team)
        lineups = Counter(" ".join(to_id(s) for s in tr.played[k]) for k in tr.played if k not in before)
        return {"name": team.name, "games": games, "opp": {m.opponent.name: [m.wins, m.games] for m in r.matchups},
                "lineups": dict(lineups), "species": [to_id(s.species) for s in team.sets], "paste": team.to_showdown()}
    data = asyncio.run(go())
    old = json.loads(out.read_text()) if out.exists() else None
    if old and not data["lineups"]:
        data["lineups"] = old.get("lineups", {})     # all games came from the result cache
    out.write_text(json.dumps(data))
    return data


def cmd_eval(games: int, names: list[str], random_bring: bool = False):
    showdown.ensure_server(); DIR.mkdir(parents=True, exist_ok=True)
    opps = heldout_all()
    for n in names:
        t0 = time.perf_counter()
        if random_bring:
            d = evaluate(get_team(n), games, opps, DIR / f"{slug(n)}-random.json", policy=RANDOM)
        else:
            d = evaluate(get_team(n), games, opps, DIR / f"{slug(n)}.json")
        w = sum(v[0] for v in d["opp"].values()); g = sum(v[1] for v in d["opp"].values())
        print(f"{n[:60]:60} {wilson(w, g)[0]:5.1f}%  {g} games  {time.perf_counter() - t0:.0f}s", flush=True)


def load(name: str, random_bring: bool = False) -> dict:
    return json.loads((DIR / f"{slug(name)}{'-random' if random_bring else ''}.json").read_text())


def is_real(opp_name: str) -> bool:
    return opp_name.startswith("pkmn-")


def subset(d: dict, real: bool | None) -> dict:
    """d restricted to the 34 real pkmn teams (real=True), the 150 generated ones (False) or all (None)."""
    if real is None:
        return d
    return dict(d, opp={k: v for k, v in d["opp"].items() if is_real(k) == real})


def rate(d: dict) -> tuple[float, float, float]:
    w = sum(v[0] for v in d["opp"].values()); g = sum(v[1] for v in d["opp"].values())
    return wilson(w, g)


def paired(a: dict, b: dict) -> tuple[float, float, int]:
    """Mean per-opponent difference a - b (points) and its standard error, clustered by opponent."""
    keys = [k for k in a["opp"] if k in b["opp"]]
    ds = [100 * (a["opp"][k][0] / a["opp"][k][1] - b["opp"][k][0] / b["opp"][k][1]) for k in keys]
    n = len(ds); m = sum(ds) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in ds) / (n - 1))
    return m, sd / math.sqrt(n), n


def bring_rates(d: dict) -> dict:
    n = sum(d["lineups"].values()) or 1
    out = {}
    for sp in d["species"]:
        b = sum(v for k, v in d["lineups"].items() if sp in k.split())
        lead = sum(v for k, v in d["lineups"].items() if k.split()[0] == sp)
        out[sp] = (100 * b / n, 100 * lead / n)
    return out


def worst(d: dict, k: int = 5):
    rows = sorted(d["opp"].items(), key=lambda kv: kv[1][0] / kv[1][1])[:k]
    return [(name, 100 * w / g) for name, (w, g) in rows]


def table(base: str, ref: str, names: list[str], m_adjust: int | None = None, out=print):
    B, R = load(base), load(ref)
    m = m_adjust or max(1, len([n for n in names if n not in (base, ref)]))
    z = None
    out(f"Paired differences: per-opponent mean, t CI clustered by opponent; adjusted CI = Bonferroni over {m} finalists.")
    out("| team | held-out win % [95% CI] | vs base [95% CI] | vs base, adjusted CI | vs ref [95% CI] | worst 5 matchups |")
    out("|---|---|---|---|---|---|")
    for n in [base, ref] + [x for x in names if x not in (base, ref)]:
        d = load(n)
        w = sum(v[0] for v in d["opp"].values()); g = sum(v[1] for v in d["opp"].values())
        p, lo, hi = wilson(w, g)
        cells = []
        for other, adj in ((B, False), (B, True), (R, False)):
            if d["name"] == other["name"]:
                cells.append("–"); continue
            mu, se, k = paired(d, other)
            q = t_quantile(k - 1, 1 - 0.025 / (m if adj else 1))
            cells.append(f"{mu:+.1f} [{mu - q * se:+.1f}, {mu + q * se:+.1f}]")
        ws = "; ".join(f"{o.split('/')[-1][:22]} {r:.0f}%" for o, r in worst(d))
        out(f"| {n.split('/')[-1]} | {p:.1f} [{lo:.1f}, {hi:.1f}] | {cells[0]} | {cells[1]} | {cells[2]} | {ws} |")
    out("\nBring / lead rates (% of games):")
    for n in [base, ref] + [x for x in names if x not in (base, ref)]:
        br = bring_rates(load(n))
        out(f"- {n.split('/')[-1]}: " + ", ".join(f"{sp} {b:.0f}/{l:.0f}" + (" **<5%**" if b < 5 else "") for sp, (b, l) in br.items()))


def ci(mu, se, k, m=1):
    q = t_quantile(k - 1, 1 - 0.025 / m)
    return mu - q * se, mu + q * se


def fmt_ci(mu, se, k, m=1):
    lo, hi = ci(mu, se, k, m)
    return f"{mu:+.1f} [{lo:+.1f}, {hi:+.1f}]"


def welch_gap(d: dict) -> tuple[float, float, float]:
    """Real-team minus generated-team mean per-opponent win rate (points), Welch 95% CI."""
    xs = [100 * w / g for k, (w, g) in d["opp"].items() if is_real(k)]
    ys = [100 * w / g for k, (w, g) in d["opp"].items() if not is_real(k)]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    vx = sum((x - mx) ** 2 for x in xs) / (len(xs) - 1); vy = sum((y - my) ** 2 for y in ys) / (len(ys) - 1)
    a, b = vx / len(xs), vy / len(ys)
    se = math.sqrt(a + b)
    df = (a + b) ** 2 / (a * a / (len(xs) - 1) + b * b / (len(ys) - 1))
    q = t_quantile(df)
    return mx - my, mx - my - q * se, mx - my + q * se


def label(lo, hi) -> str:
    return "beats Takeout" if lo > 0 else "worse than Takeout" if hi < 0 else "level with Takeout"


def report(base: str, ref: str, names: list[str], out=print):
    """Addendum 2: pass rule vs BASE, Takeout bar vs REF (both Bonferroni over 12), generated/real split, bot/random bring."""
    B, R = load(base), load(ref)
    fins = [x for x in names if x not in (base, ref)]
    m = M_FINALISTS
    out(f"### 1. Held-out, bot's bring (184 opponents x 20 games, shared seeds). Adjusted CIs: Bonferroni over {m}.")
    out("| team | win % [95% CI] | vs The Last in Line, adjusted CI | passes | vs Takeout, adjusted CI | Takeout bar | worst 5 matchups |")
    out("|---|---|---|---|---|---|---|")
    rows = []
    for n in [base, ref] + fins:
        d = load(n)
        p, lo, hi = rate(d)
        c1 = c2 = "–"; ok = lab = "–"
        if n != base:
            mu, se, k = paired(d, B); l1, h1 = ci(mu, se, k, m); c1 = fmt_ci(mu, se, k, m)
            ok = "**yes**" if l1 > 0 else "no"
        if n != ref:
            mu, se, k = paired(d, R); l2, h2 = ci(mu, se, k, m); c2 = fmt_ci(mu, se, k, m)
            lab = label(l2, h2) if n in fins else "–"
        ws = "; ".join(f"{o[:14]} {r:.0f}%" for o, r in worst(d))
        out(f"| {n.split('/')[-1]} | {p:.1f} [{lo:.1f}, {hi:.1f}] | {c1} | {ok} | {c2} | {lab} | {ws} |")
    out("\n### 2. Generated (150) vs real pkmn (34) opponents. Unadjusted 95% CIs (t, 149 / 33 df); Welch CI for the gap.")
    out("| team | generated win % | real win % | real − generated [95% CI] | vs LiL gen / real | vs Takeout gen / real | flag |")
    out("|---|---|---|---|---|---|---|")
    for n in [base, ref] + fins:
        d = load(n)
        g, r = subset(d, False), subset(d, True)
        pg, lg, hg = rate(g); pr, lr, hr = rate(r)
        gap, gl, gh = welch_gap(d)
        cells = []
        flags = []
        for other, nm in ((B, base), (R, ref)):
            if n == nm:
                cells.append("–"); continue
            a = fmt_ci(*paired(g, subset(other, False))); b = fmt_ci(*paired(r, subset(other, True)))
            cells.append(f"{a} / {b}")
            if nm == ref and n in fins:
                lo_r, hi_r = ci(*paired(r, subset(other, True)))
                if hi_r < 0:
                    flags.append("(a) below Takeout on real")
        if gh < 0 and n in fins:
            flags.append("(b) real < generated")
        out(f"| {n.split('/')[-1]} | {pg:.1f} [{lg:.1f}, {hg:.1f}] | {pr:.1f} [{lr:.1f}, {hr:.1f}] | {gap:+.1f} [{gl:+.1f}, {gh:+.1f}] | "
            f"{cells[0]} | {cells[1]} | {'; '.join(flags) or ('–' if n not in fins else 'none')} |")
    out("\n### 3. Bot's bring vs uniform random bring (same opponents and seeds)")
    out("| team | bot bring % | random bring % | random − bot [95% CI] | brought < 5% by the bot |")
    out("|---|---|---|---|---|")
    for n in [base, ref] + fins:
        d = load(n)
        try:
            rd = load(n, random_bring=True)
        except FileNotFoundError:
            out(f"| {n.split('/')[-1]} | {rate(d)[0]:.1f} | (not played) | | |"); continue
        dead = [sp for sp, (b, _) in bring_rates(d).items() if b < 5]
        out(f"| {n.split('/')[-1]} | {rate(d)[0]:.1f} | {rate(rd)[0]:.1f} | {fmt_ci(*paired(rd, d))} | {', '.join(dead) or '–'} |")
    out("\n### Bring / lead rates with the bot's bring (% of games)")
    for n in [base, ref] + fins:
        br = bring_rates(load(n))
        out(f"- {n.split('/')[-1]}: " + ", ".join(f"{sp} {b:.0f}/{l:.0f}" + (" **<5%**" if b < 5 else "") for sp, (b, l) in br.items()))


def cmd_h2h(games: int, base: str, names: list[str]):
    showdown.ensure_server(); DIR.mkdir(parents=True, exist_ok=True)
    bt = get_team(base)
    for n in names:
        d = evaluate(get_team(n), games, [bt], DIR / f"h2h-{slug(n)}.json")
        w, g = next(iter(d["opp"].values()))
        p, lo, hi = wilson(w, g)
        print(f"{n.split('/')[-1][:60]:60} vs {base.split('/')[-1]}: {p:.1f}% [{lo:.1f}, {hi:.1f}] ({g} games)", flush=True)


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "eval":
        cmd_eval(int(sys.argv[2]), sys.argv[3:])
    elif c == "table":
        table(sys.argv[2], sys.argv[3], sys.argv[4:])
    elif c == "h2h":
        cmd_h2h(int(sys.argv[2]), sys.argv[3], sys.argv[4:])
    elif c == "eval-random":
        cmd_eval(int(sys.argv[2]), sys.argv[3:], random_bring=True)
    elif c == "report":
        report(sys.argv[2], sys.argv[3], sys.argv[4:])
