"""The Battle Lab benchmark pool: 12 fixed Reg M-C teams to calibrate the bot against the real lab.

`benchmarks/battle-lab-team-sheets.md` holds the sheets (2 exact with stat points, 10 open team
sheets without spreads). `build_pool` turns them into `benchmarks/battle_lab_mc.json`, filling every
missing spread and recording it as *guessed* in the provenance:

  1. the most common Smogon M-C spread for that forme with the sheet's own nature (the nature is
     never changed); if Smogon has the forme but no spread with that nature, its top spread's
     stat points are used with the sheet nature, flagged `nature_matched: false`;
  2. otherwise Pikalytics' Reg M-C top spread for the species, same rules;
  3. otherwise the spread stays empty and is flagged.

Exact sheets (teams 8 and 10) are used as written, abilities included: the placeholder base
abilities the file flags (Intimidate, Torrent, Blaze, Trace) stay as listed and are recorded.
The pool is stored, so benchmark runs are identical on every machine and need no network.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, replace
from pathlib import Path

from . import showdown
from .formats import get_format
from .stats import Spread, UsageStats
from .teams import STATS, Team, parse_set

BENCH_DIR = showdown.PACKAGE_ROOT / "benchmarks"
SHEETS = BENCH_DIR / "battle-lab-team-sheets.md"
POOL_JSON = BENCH_DIR / "battle_lab_mc.json"
LAB_JSON = BENCH_DIR / "battle_lab_results.json"
FORMAT = "gen9championsvgc2026regmc"

# the lab's opponent names, in the order of the sheets file
LAB_NAMES = ("Charizard Tailwind", "Raichu Salamence", "Archaludon Rain", "Staraptor Raichu",
             "Volcarona Glimmora", "Sand", "Gengar Perish", "Blastoise Salamence", "Golisopod Raichu",
             "Sun TR", "Tailroom", "Snow")

# abilities the sheets file marks as placeholders (the source listed only the post-Mega ability);
# they are kept as listed, and recorded in the provenance
PLACEHOLDER_ABILITIES = {
    8: {"Salamence": "Intimidate", "Blastoise": "Torrent"},
    10: {"Charizard": "Blaze", "Gardevoir": "Trace"},
}


@dataclass
class SheetTeam:
    number: int
    name: str
    player: str
    status: str                 # "EXACT" | "PARTIAL"
    sets_text: str


def parse_sheets(path: Path = SHEETS) -> list[SheetTeam]:
    text = path.read_text(encoding="utf-8")
    teams = []
    for m in re.finditer(r"^## (\d+)\. (.+?)\s*\((EXACT|PARTIAL)[^)]*\)\s*$(.*?)(?=^## \d+\. |\Z)", text, re.M | re.S):
        n = int(m.group(1))
        code = re.search(r"```\n(.*?)```", m.group(4), re.S)
        player = re.split(r"\s+[-—]\s+", m.group(2))[0].strip()
        teams.append(SheetTeam(n, LAB_NAMES[n - 1], player, m.group(3), code.group(1)))
    if [t.number for t in teams] != list(range(1, 13)):
        raise ValueError(f"expected 12 teams in {path.name}, found {[t.number for t in teams]}")
    return teams


def _spread_for(forme: str, species: str, nature: str, smogon: UsageStats, pk_page, smogon_label: str):
    """(evs, provenance) for one set, or (None, provenance) if no source has a spread."""
    entry = smogon.get(forme) or smogon.get(species)
    if entry and entry.spreads:
        ranked = list(entry.spreads.items())
        same = [(s, p) for s, p in ranked if s.nature.lower() == nature.lower()]
        sp, prob = (same or ranked)[0]
        return sp.evs, {"status": "guessed", "source": f"smogon {smogon_label}", "forme": entry.name,
                        "probability": round(prob, 4), "nature_matched": bool(same),
                        "source_nature": sp.nature, "sheet_nature": nature}
    if pk_page is not None and pk_page.top_spread:
        pn, evs, prob = pk_page.top_spread
        return evs, {"status": "guessed", "source": f"pikalytics {FORMAT} top spread", "forme": species,
                     "probability": round(prob, 4), "nature_matched": pn.lower() == nature.lower(),
                     "source_nature": pn, "sheet_nature": nature}
    return None, {"status": "guessed", "source": None, "forme": species, "note": "no Smogon or Pikalytics spread"}


def build_pool(smogon: UsageStats | None = None, dex=None, pikalytics_client=None, sheets: Path = SHEETS) -> dict:
    """The benchmark pool as a JSON-ready dict (teams, showdown text, per-field provenance)."""
    from .dex import Dex
    from . import pikalytics as pk
    spec = get_format("doubles-mc")
    smogon = smogon or UsageStats.load(spec.stats)
    dex = dex or Dex.load(FORMAT)
    label = str(spec.stats)
    out = {"format": FORMAT, "built_from": sheets.name, "smogon": label, "teams": []}
    for st in parse_sheets(sheets):
        sets, sets_prov = [], []
        for block in re.split(r"\n\s*\n", st.sets_text.strip()):
            s = parse_set(block, scale="sp")
            prov: dict = {"species": s.species}
            if st.status == "EXACT":
                prov["spread"] = {"status": "exact", "source": "team sheet (stat points)"}
            else:
                forme = dex.mega_forme(s.species, s.item) or s.species
                page = None
                entry = smogon.get(forme) or smogon.get(s.species)
                if not (entry and entry.spreads) and pikalytics_client is not None:
                    try:
                        page = pk.parse_species(pikalytics_client.species(FORMAT, s.species).text)
                    except pk.PikalyticsError:
                        page = None
                evs, prov["spread"] = _spread_for(forme, s.species, s.nature, smogon, page, label)
                if evs is not None:
                    s = replace(s, evs=tuple(evs))
            if (ph := PLACEHOLDER_ABILITIES.get(st.number, {}).get(s.species)):
                assert s.ability == ph, (st.number, s.species, s.ability)
                prov["ability"] = {"status": "placeholder", "value": ph,
                                   "note": "source listed only the post-Mega ability; kept as listed"}
            sets.append(s)
            sets_prov.append(prov)
        team = Team(tuple(sets), name=st.name, format=FORMAT, folder="Battle Lab")
        out["teams"].append({"number": st.number, "name": st.name, "player": st.player, "status": st.status,
                             "showdown": team.to_showdown(), "sets": sets_prov})
    return out


def save_pool(pool: dict, path: Path = POOL_JSON) -> None:
    path.write_text(json.dumps(pool, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_pool(path: Path = POOL_JSON) -> tuple[list[Team], dict]:
    """The stored benchmark teams (building the file first if it does not exist) and their provenance."""
    if not path.exists():
        from . import pikalytics as pk
        save_pool(build_pool(pikalytics_client=pk.Client()), path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    teams = []
    for t in raw["teams"]:
        sets = tuple(parse_set(b, scale="sp") for b in re.split(r"\n\s*\n", t["showdown"].strip()))
        teams.append(Team(sets, name=t["name"], format=raw["format"], folder="Battle Lab"))
    return teams, raw


def guessed_fields(raw: dict) -> int:
    return sum(1 for t in raw["teams"] for s in t["sets"] if s["spread"]["status"] == "guessed")


# ---- comparison with the real lab --------------------------------------------------------

def lab_reference(team_name: str, path: Path = LAB_JSON) -> dict | None:
    if not path.exists():
        return None
    refs = json.loads(path.read_text(encoding="utf-8"))
    for key, ref in refs.items():       # "Search/Top 1 (reconstructed)" matches the lab's "Search/Top 1"
        if team_name == key or team_name.startswith(key + " (") or team_name in ref.get("names", ()):
            return ref
    return None


def spearman(xs: list[float], ys: list[float]) -> float:
    from .statscompare import spearman as sp
    return sp(xs, ys)


def pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    vx, vy = sum((a - mx) ** 2 for a in xs), sum((b - my) ** 2 for b in ys)
    return cov / math.sqrt(vx * vy) if vx and vy else float("nan")


def per_opponent(result) -> dict[str, float]:
    """name -> win rate (0-1) for an EvalResult against the benchmark teams."""
    return {m.opponent.name: m.rate for m in result.matchups}


def lab_table(name: str, ours: dict[str, float], lab: dict) -> tuple[list[str], dict]:
    """Side-by-side lines (ours vs lab, percent) and summary numbers."""
    rows = [(n, ours[n] * 100, lab["by_opponent"][n]) for n in LAB_NAMES]
    mine = sum(r[1] for r in rows) / len(rows)
    stats = {"overall_ours": mine, "overall_lab": lab["overall"], "gap": mine - lab["overall"],
             "mae": sum(abs(r[1] - r[2]) for r in rows) / len(rows),
             "spearman": spearman([r[1] for r in rows], [r[2] for r in rows]),
             "pearson": pearson([r[1] for r in rows], [r[2] for r in rows])}
    lines = [f"  {'opponent':20} {'ours':>6} {'lab':>6} {'diff':>6}"]
    lines += [f"  {n:20} {o:5.0f}% {l:5.0f}% {o - l:+6.0f}" for n, o, l in rows]
    lines.append(f"  {'OVERALL':20} {mine:5.1f}% {lab['overall']:5.1f}% {mine - lab['overall']:+6.1f}")
    lines.append(f"  gap {stats['gap']:+.1f} pts; mean |diff| {stats['mae']:.1f} pts; "
                 f"rank correlation {stats['spearman']:.2f} (Spearman), {stats['pearson']:.2f} (Pearson)")
    return lines, stats


# ---- the user's real practice games as ground truth ------------------------------------------------------

PRACTICE_JSON = BENCH_DIR / "practice_results.json"


def load_practice(path: Path = PRACTICE_JSON) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["results"] if path.exists() else []


def _binom_tail(n: int, k: int, p: float, lower: bool) -> float:
    """P(W <= k) if `lower`, else P(W >= k), for W ~ Binomial(n, p)."""
    ks = range(0, k + 1) if lower else range(k, n + 1)
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in ks)


def practice_check(team_name: str, ours: dict[str, float], records: list[dict] | None = None) -> list[dict]:
    """Compare a bot's per-opponent win rates with the real practice games for `team_name`.

    For each recorded opponent: the bot's rate p, the chance of a record at least this bad / good under p, a
    verdict (`consistent`, `bot too optimistic`, `bot too pessimistic`: the real record is in a <5% tail), and the
    log-likelihood of the real record under p (higher = the bot explains it better; sum it to compare bots).
    With a handful of games almost nothing is rejected, so treat this as a sanity check that grows with data."""
    out = []
    for rec in records if records is not None else load_practice():
        if rec["team"] != team_name or rec["opponent"] not in ours:
            continue
        w, l = rec["wins"], rec["losses"]
        n = w + l
        p = min(0.99, max(0.01, ours[rec["opponent"]]))
        low = _binom_tail(n, w, p, lower=True)
        high = _binom_tail(n, w, p, lower=False)
        verdict = "bot too optimistic" if low < 0.05 else "bot too pessimistic" if high < 0.05 else "consistent"
        out.append({"opponent": rec["opponent"], "record": f"{w}-{l}", "bot_rate": p, "p_this_bad": low,
                    "p_this_good": high, "verdict": verdict,
                    "loglik": w * math.log(p) + l * math.log(1 - p), "notes": rec.get("notes", "")})
    return out


# ---- cross-play: our policy x their policy, and the robust score --------------------------------------------

def robust_scores(cells: dict[tuple[str, str], float]) -> dict:
    """`cells[(ours, theirs)]` = overall win rate (percent) of our policy against the opponent policy.

    Per our policy: the mean and the minimum over the opponent policies (and which one is the worst). `"all"`
    summarises every cell. The robust score is the minimum: a team that only wins against the policy it was
    tuned against is not robust."""
    out: dict = {}
    for ours in sorted({o for o, _ in cells}):
        row = {t: v for (o, t), v in cells.items() if o == ours}
        worst = min(row, key=row.get)
        out[ours] = {"mean": sum(row.values()) / len(row), "min": row[worst], "worst_vs": worst}
    vals = list(cells.values())
    out["all"] = {"mean": sum(vals) / len(vals), "min": min(vals)}
    return out


def matrix_lines(policies_ours: list[str], policies_theirs: list[str], cells: dict[tuple[str, str], float]) -> list[str]:
    w = max(len(p) for p in policies_theirs + policies_ours) + 2
    head = f"  {'ours / theirs':{w + 4}}" + "".join(f"{t:>{w}}" for t in policies_theirs) + f"{'mean':>8}{'min':>8}"
    rob = robust_scores(cells)
    rows = [head]
    for o in policies_ours:
        rows.append(f"  {o:{w + 4}}" + "".join(f"{cells[(o, t)]:>{w - 1}.1f}%" for t in policies_theirs)
                    + f"{rob[o]['mean']:>7.1f}%{rob[o]['min']:>7.1f}%")
    return rows


def sheets_change(open_by_opp: dict[str, float], closed_by_opp: dict[str, float], games: int = 100) -> dict:
    """How one cell moves from open to closed sheets: overall change, rank correlation of the two per-opponent
    profiles, and the opponents whose rate moved by more than 2 standard errors of the difference."""
    names = [n for n in LAB_NAMES if n in open_by_opp and n in closed_by_opp]
    o = [open_by_opp[n] * 100 for n in names]
    c = [closed_by_opp[n] * 100 for n in names]
    big = []
    for n, a, b in zip(names, o, c):
        se = math.sqrt((a * (100 - a) + b * (100 - b)) / games) if games else 0
        if abs(b - a) > 2 * max(se, 1e-9):
            big.append((n, b - a))
    return {"overall": sum(c) / len(c) - sum(o) / len(o), "rank_corr": spearman(o, c) if len(set(o)) > 1 and len(set(c)) > 1
            else float("nan"), "moved": big}


def spearman_bootstrap(counts: dict[str, tuple[float, int]], lab: dict[str, float], n: int = 4000,
                       seed: int = 1) -> tuple[float, float, float]:
    """Spearman of per-opponent win rates against the lab, with a 95% bootstrap interval.

    `counts[name] = (wins, games)`. Each draw resamples the opponents with replacement and redraws every win rate
    from its Beta posterior, so the interval covers both 12 noisy points and the noise inside each point."""
    import random
    rng = random.Random(seed)
    names = list(counts)
    point = spearman([counts[k][0] / counts[k][1] * 100 for k in names], [lab[k] for k in names])
    draws = []
    for _ in range(n):
        idx = [rng.choice(names) for _ in names]
        ys = [lab[k] for k in idx]
        xs = [rng.betavariate(counts[k][0] + 0.5, counts[k][1] - counts[k][0] + 0.5) * 100 for k in idx]
        if len(set(ys)) > 1 and len(set(xs)) > 1:
            draws.append(spearman(xs, ys))
    draws.sort()
    return point, draws[int(0.025 * (len(draws) - 1))], draws[int(0.975 * (len(draws) - 1))]


# ---- noise: how many games, and paired comparisons --------------------------------------------------------

def games_for_halfwidth(p: float = 0.5, half: float = 0.05, z: float = 1.96) -> int:
    """Games per opponent for a normal-approximation CI of +-`half` around a win rate of p (worst case at 0.5)."""
    return math.ceil(z * z * p * (1 - p) / (half * half))


def halfwidth(wins: float, n: int, z: float = 1.96) -> float:
    """Wilson half-width of a win rate (0-1)."""
    p = wins / n
    return z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)


def paired_by_opponent(a: dict[str, tuple[float, int]], b: dict[str, tuple[float, int]]) -> dict:
    """Policy/scorer A vs B over the same opponents (`name -> (wins, games)`).

    Each opponent's difference has a binomial standard error (an upper bound when the two sides share random numbers,
    since they then correlate positively); the mean difference over opponents is paired across opponents, so the
    spread between opponents (which is large) cancels, and its interval comes from the spread of the paired
    differences. `moved` lists the opponents whose own difference is more than 2 standard errors."""
    names = [n for n in a if n in b]
    diffs, ses = {}, {}
    for n in names:
        (wa, na), (wb, nb) = a[n], b[n]
        pa, pb = wa / na, wb / nb
        diffs[n] = pa - pb
        ses[n] = math.sqrt(pa * (1 - pa) / na + pb * (1 - pb) / nb)
    k = len(names)
    mean = sum(diffs.values()) / k
    sd = math.sqrt(sum((d - mean) ** 2 for d in diffs.values()) / (k - 1)) if k > 1 else 0.0
    t = {1: 12.7, 2: 4.3, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23, 11: 2.2, 12: 2.18}
    half = t.get(k - 1, 2.0) * sd / math.sqrt(k) if k > 1 else float("nan")
    return {"diff": diffs, "se": ses, "mean": mean, "ci": (mean - half, mean + half),
            "moved": sorted(n for n in names if abs(diffs[n]) > 2 * ses[n])}
