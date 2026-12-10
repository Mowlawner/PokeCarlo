"""How far to trust Pikalytics: compare it with Smogon on the same format, and find what is new.

Pikalytics is per species, Smogon per forme, so Smogon is folded to species first (Megas
collapse onto their base species, usage-weighted for moves/items). Pikalytics' usage is a
share of teams and Smogon's is a rating-weighted share of slots, so only *ranks* of usage
are compared, not the values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .stats import UsageStats

_MEGA_RE = re.compile(r"-Mega(-[XYZ])?$")


def spearman(xs: list[float], ys: list[float]) -> float:
    def ranks(v: list[float]) -> list[float]:
        order = sorted(range(len(v)), key=lambda i: v[i])
        out = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                out[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return out

    rx, ry = ranks(xs), ranks(ys)
    n = len(rx)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    return cov / (vx * vy) ** 0.5 if vx and vy else float("nan")


def species_of(forme: str, known: set[str]) -> str:
    """Smogon forme -> Pikalytics species name (Floette-Mega -> Floette-Eternal)."""
    base = _MEGA_RE.sub("", forme)
    if base in known:
        return base
    for k in sorted(known):
        if k.startswith(base + "-"):
            return k
    return base


@dataclass
class SpeciesTable:
    usage: float
    moves: dict[str, float]
    items: dict[str, float]


def fold_smogon(stats: UsageStats, known: set[str]) -> dict[str, SpeciesTable]:
    acc: dict[str, dict] = {}
    for forme, u in stats.species.items():
        a = acc.setdefault(species_of(forme, known), {"usage": 0.0, "moves": {}, "items": {}})
        a["usage"] += u.usage
        for key in ("moves", "items"):
            for k, p in getattr(u, key).items():
                a[key][k] = a[key].get(k, 0.0) + p * u.usage
    out = {}
    for sp, a in acc.items():
        w = a["usage"] or 1.0
        out[sp] = SpeciesTable(a["usage"], {k: v / w for k, v in a["moves"].items()},
                               {k: v / w for k, v in a["items"].items()})
    return out


def _top_p(d: dict[str, float], k: int) -> list[float]:
    return sorted(d.values(), reverse=True)[:k]


def _top(d: dict[str, float], k: int) -> list[str]:
    return [x for x, _ in sorted(d.items(), key=lambda kv: -kv[1])[:k]]


@dataclass
class Comparison:
    format_pk: str
    smogon: str
    n_pikalytics: int
    n_smogon: int
    shared: list[str]
    spearman_usage: float
    top10_overlap: int
    top20_overlap: int
    move_top3_overlap: float        # mean |top3 ∩ top3| / 3 over shared species
    move_top1_agree: float
    item_top1_agree: float
    item_top3_overlap: float
    move_share_mae: float           # mean |dShare| over Pikalytics' top-3 moves; shares are of the top-10 total,
                                    # so a different probability scale (see pk_move_sum) cancels out
    pk_move_sum: float              # median sum of Pikalytics' top-10 move P (Smogon: 4.0 = P(move in set))
    only_pikalytics: list[str] = field(default_factory=list)
    biggest_rank_moves: list[tuple[str, int, int]] = field(default_factory=list)   # species, pk rank, smogon rank
    per_species: dict[str, dict] = field(default_factory=dict)

    def lines(self) -> list[str]:
        return [
            f"Pikalytics {self.format_pk} ({self.n_pikalytics} species) vs Smogon {self.smogon} "
            f"({self.n_smogon} species), {len(self.shared)} in common",
            f"  usage rank correlation (Spearman, shared species): {self.spearman_usage:.3f}",
            f"  top-10 species overlap {self.top10_overlap}/10, top-20 overlap {self.top20_overlap}/20",
            f"  top-3 moves overlap {self.move_top3_overlap:.1%}; top move agrees {self.move_top1_agree:.1%}; "
            f"mean |d share| on those moves {self.move_share_mae:.3f}",
            f"  Pikalytics move probabilities sum to {self.pk_move_sum:.2f} over the top 10 (Smogon ~4.0): "
            + ("same scale" if self.pk_move_sum >= 3.0 else "different scale - likely revealed-move rates; "
                                                            "absolute move P are not comparable"),
            f"  top item agrees {self.item_top1_agree:.1%}; top-3 items overlap {self.item_top3_overlap:.1%}",
            f"  in Pikalytics' top 50 but absent from Smogon: {', '.join(self.only_pikalytics) or '-'}",
            "  biggest rank differences (species: Pikalytics rank vs Smogon rank among shared): "
            + ", ".join(f"{s} {a} vs {b}" for s, a, b in self.biggest_rank_moves),
        ]


def compare(index, pages: dict, smogon: UsageStats, smogon_label: str) -> Comparison:
    """index/pages: FormatIndex and {name: SpeciesPage} from pikalytics.fetch_all."""
    known = {r.name for r in index.rows}
    sm = fold_smogon(smogon, known)
    shared = [r.name for r in index.rows if r.name in sm and r.name in pages]
    pk_use = [next(r.usage for r in index.rows if r.name == n) for n in shared]
    sm_use = [sm[n].usage for n in shared]
    rho = spearman(pk_use, sm_use) if len(shared) > 2 else float("nan")

    pk_order = [r.name for r in index.rows]
    sm_order = [n for n, _ in sorted(sm.items(), key=lambda kv: -kv[1].usage)]
    m3 = m1 = i1 = i3 = mae = 0.0
    mae_n = 0
    per = {}
    for n in shared:
        pm, sm_m = pages[n].moves, sm[n].moves
        t3p, t3s = _top(pm, 3), _top(sm_m, 3)
        o3 = len(set(t3p) & set(t3s)) / 3
        m3 += o3
        m1 += bool(t3p and t3s and t3p[0] == t3s[0])
        ti_p, ti_s = _top(pages[n].items, 3), _top(sm[n].items, 3)
        i1 += bool(ti_p and ti_s and ti_p[0] == ti_s[0])
        i3 += len(set(ti_p) & set(ti_s)) / 3
        tp, ts = sum(_top_p(pm, 10)) or 1.0, sum(_top_p(sm_m, 10)) or 1.0
        for mv in t3p:
            mae += abs(pm[mv] / tp - sm_m.get(mv, 0.0) / ts)
            mae_n += 1
        per[n] = {"moves_pk": t3p, "moves_smogon": t3s, "items_pk": ti_p, "items_smogon": ti_s}
    k = max(len(shared), 1)
    pk_rank = {n: i + 1 for i, n in enumerate(n for n in pk_order if n in shared)}
    sm_rank = {n: i + 1 for i, n in enumerate(n for n in sm_order if n in shared)}
    moves = sorted(shared, key=lambda n: -abs(pk_rank[n] - sm_rank[n]))[:5]
    return Comparison(
        format_pk=index.format, smogon=smogon_label, n_pikalytics=len(index.rows), n_smogon=len(sm),
        shared=shared, spearman_usage=rho,
        top10_overlap=len(set(pk_order[:10]) & set(sm_order[:10])),
        top20_overlap=len(set(pk_order[:20]) & set(sm_order[:20])),
        move_top3_overlap=m3 / k, move_top1_agree=m1 / k, item_top1_agree=i1 / k, item_top3_overlap=i3 / k,
        move_share_mae=mae / mae_n if mae_n else float("nan"),
        pk_move_sum=sorted(sum(p.moves.values()) for p in pages.values())[len(pages) // 2] if pages else 0.0,
        only_pikalytics=[n for n in pk_order if n not in sm],
        biggest_rank_moves=[(n, pk_rank[n], sm_rank[n]) for n in moves], per_species=per)


@dataclass
class NewlyLegal:
    species: list[tuple[str, int, float, bool]]     # name, rank, usage, also in Pikalytics M-C top 50
    formes: list[str]                               # formes on M-D featured teams with no Smogon M-C entry
    targets: dict[str, tuple[int | None, float | None]]   # spot-check names -> (M-D rank, usage)

    def lines(self) -> list[str]:
        out = [f"{len(self.species)} species in Pikalytics' M-D top 50 with no Smogon M-C usage:"]
        out += [f"  #{r:<3} {n:18} {u:6.2%}  {'(was in Pikalytics M-C top 50)' if was else ''}"
                for n, r, u, was in self.species]
        out.append(f"formes on M-D featured teams with no Smogon M-C entry: {', '.join(self.formes) or '-'}")
        for n, (r, u) in self.targets.items():
            out.append(f"  {n}: " + (f"M-D rank #{r}, usage {u:.2%}" if r else "not in the M-D top 50"))
        return out


def newly_legal(md_index, md_pages: dict, mc_smogon: UsageStats, mc_index=None,
                targets=("Heatran", "Latias", "Latios")) -> NewlyLegal:
    known = {r.name for r in md_index.rows}
    smogon_species = {species_of(f, known) for f in mc_smogon.species}
    mc_pk = {r.name for r in mc_index.rows} if mc_index else set()
    species = [(r.name, r.rank, r.usage, r.name in mc_pk) for r in md_index.rows if r.name not in smogon_species]
    seen = set(md_index.team_formes).union(*(p.team_formes for p in md_pages.values()))
    formes = sorted(f for f in seen if f not in mc_smogon.species)
    by = {r.name: r for r in md_index.rows}
    return NewlyLegal(species, formes, {t: ((by[t].rank, by[t].usage) if t in by else (None, None)) for t in targets})
