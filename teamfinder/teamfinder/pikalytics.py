"""Pikalytics as a second usage-stats source (Champions doubles).

Data comes from Pikalytics' markdown endpoints for automated clients (robots.txt allows
them; /llms.txt documents them):

    /ai/pokedex/{format}            top-50 species table (usage %, win rate, record)
    /ai/pokedex/{format}/{Species}  moves / abilities / items / teammates / top spread

Data © Pikalytics - results that cite it must say "According to Pikalytics" and name the
format (see `attribution`).

Politeness: one request per page, >= 1.5 s between network requests, a generic
User-Agent, and every response is cached on disk with its fetch date, so re-runs never
refetch (delete the cache directory to refresh).

How it maps onto the Smogon-shaped `UsageStats`
  * Pikalytics reports per *species*; Smogon per *battle forme*. A species entry is split
    into a base forme and one forme per Mega stone, with usage x stone share. Stone ->
    forme comes from the format's dex when available, else from the Smogon fallback's
    Mega entries, else a naming heuristic (`provenance["stone_map"]` says which).
  * Moves/items/abilities are normalised to ids like Smogon's. Pikalytics lists only the
    top 10 moves and items; the top-10 moves already sum to ~4 so they are comparable.
  * Abilities are the base species' (Pikalytics does not list the Mega ability; the pool
    uses the base forme's abilities for Megas anyway).
  * Tera: Pikalytics reports "not applicable" for Champions, so nothing to import.

What Pikalytics lacks, and the fallback (Smogon, `spec.stats`, 2026-11 M-C by default):
  * spreads    - only the single most common spread -> Smogon's spreads for that forme; if
                 Smogon has none (a species new to the format) the Pikalytics top spread
                 is used alone.
  * teammates  - only a flat top-6, no pairwise table -> Smogon's table for that forme with
                 Pikalytics' six values laid over it (Pikalytics is current; Smogon is
                 the older, broader metagame).
  * checks     - not published -> Smogon's.
  * species outside the Pikalytics top 50 are not imported at all.
Each species records which source every field came from (`SpeciesUsage.field_sources`);
`UsageStats.provenance` carries the totals, dates and attribution into run results.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import showdown
from .dex import to_id
from .formats import FormatSpec
from .stats import Spread, SpeciesUsage, UsageStats

BASE_URL = "https://www.pikalytics.com"
USER_AGENT = "teamfinder-stats-importer/0.1 (hobby project; one cached request per page)"
MIN_DELAY = 1.5     # seconds between network requests
MIN_MOVE_SUM = 2.5   # top-10 move P below this = revealed-move rates (M-C ladder pages sum to ~1.7); rescale
TOP_N = 50          # Pikalytics only publishes its top 50 species per format

_STAT_ORDER = ("HP", "Atk", "Def", "SpA", "SpD", "Spe")
_MEGA_RE = re.compile(r"-Mega(-[XYZ])?$")


class PikalyticsError(RuntimeError):
    pass


# ---- fetching + disk cache -----------------------------------------------------------

@dataclass(frozen=True)
class Page:
    text: str
    fetched: str        # ISO UTC timestamp of the network fetch
    from_cache: bool


def _http_get(url: str, user_agent: str, timeout: float = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": "text/markdown"})
    try:
        return _fetch_request(req, timeout)
    except urllib.error.HTTPError as e:
        raise PikalyticsError(f"{url}: HTTP {e.code}") from e


def _fetch_request(req: urllib.request.Request, timeout: float) -> str:
    import ssl
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return resp.read().decode("utf-8")


class Client:
    """Rate-limited, disk-cached GETs. `getter(url) -> str` and `sleep`/`clock` are
    injectable so tests never touch the network."""

    def __init__(self, cache_dir: Path | None = None, *, min_delay: float = MIN_DELAY,
                 user_agent: str = USER_AGENT, getter=None, sleep=time.sleep, clock=time.monotonic):
        self.cache_dir = (cache_dir or showdown.CACHE_DIR) / "pikalytics"
        self.min_delay = max(min_delay, 1.0)     # never faster than the 1 s floor
        self._getter = getter or (lambda url: _http_get(url, user_agent))
        self._sleep, self._clock = sleep, clock
        self._last: float | None = None
        self.network_requests = 0

    def _paths(self, path: str) -> tuple[Path, Path]:
        rel = re.sub(r"[^A-Za-z0-9._-]", "_", path.strip("/").removeprefix("ai/pokedex/")) or "index"
        base = str(self.cache_dir / rel)
        return Path(base + ".md"), Path(base + ".json")

    def get(self, path: str) -> Page:
        md, meta = self._paths(path)
        if md.exists() and meta.exists():
            return Page(md.read_text(encoding="utf-8"), json.loads(meta.read_text())["fetched"], True)
        if self._last is not None:
            wait = self.min_delay - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        url = BASE_URL + path
        text = self._getter(url)
        self._last = self._clock()
        self.network_requests += 1
        fetched = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        md.parent.mkdir(parents=True, exist_ok=True)
        for target, content in ((md, text), (meta, json.dumps({"url": url, "fetched": fetched}))):
            tmp = Path(str(target) + ".tmp")
            tmp.write_text(content, encoding="utf-8")
            os.replace(tmp, target)       # atomic: parallel workers never see half a file
        return Page(text, fetched, False)

    def index(self, fmt: str) -> Page:
        return self.get(f"/ai/pokedex/{fmt}")

    def species(self, fmt: str, name: str) -> Page:
        return self.get(f"/ai/pokedex/{fmt}/{urllib.parse.quote(name)}")


# ---- parsing -------------------------------------------------------------------------

@dataclass
class IndexRow:
    rank: int
    name: str
    usage: float            # share of teams, 0-1
    win_rate: float
    wins: int
    losses: int


@dataclass
class FormatIndex:
    format: str
    format_name: str
    data_updated: str
    rows: list[IndexRow]
    team_formes: set[str]   # every forme seen on the featured top teams


@dataclass
class SpeciesPage:
    name: str
    format: str
    data_updated: str
    usage: float
    games: int
    moves: dict[str, float]         # id -> P
    abilities: dict[str, float]
    items: dict[str, float]
    teammates: dict[str, float]     # display name -> P(teammate | this), species level, top 6
    top_spread: tuple[str, tuple[int, ...], float] | None      # nature, stat points, probability
    team_formes: set[str]
    fetched: str = ""


def _pct(s: str) -> float | None:
    m = re.search(r"([\d.]+)\s*%", s)
    return float(m.group(1)) / 100 if m else None


def _section(text: str, title: str) -> list[str]:
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1).splitlines() if m else []


def _bullets(lines: list[str]) -> list[tuple[str, float]]:
    out = []
    for ln in lines:
        m = re.match(r"^- \*\*(.+?)\*\*:\s*(.*)$", ln.strip())
        if m and (p := _pct(m.group(2))) is not None:
            out.append((m.group(1).strip(), p))
    return out


def _info(text: str, key: str) -> str:
    m = re.search(rf"^\|\s*\*\*{re.escape(key)}\*\*\s*\|\s*(.*?)\s*\|\s*$", text, re.M)
    return m.group(1) if m else ""


def _team_formes(text: str) -> set[str]:
    out: set[str] = set()
    for m in re.finditer(r"^\*\*Pokemon\*\*:\s*(.+)$", text, re.M):
        out.update(x.strip() for x in m.group(1).split(","))
    for m in re.finditer(r"^\|\s*\d+\s*\|[^|]*\|[^|]*\|[^|]*\|\s*([^|]+?)\s*\|\s*$", text, re.M):
        out.update(x.strip() for x in m.group(1).split(","))     # featured-teams table
    return {f for f in out if f}


def parse_index(text: str) -> FormatIndex:
    code = re.search(r"\*\*Format Code\*\*:\s*`([^`]+)`", text) or re.search(r"- \*\*Format Code\*\*: `(.+?)`", text)
    name = re.search(r"\*\*Format\*\*:\s*(.+)", text)
    upd = re.search(r"\*\*Data Updated\*\*:\s*([\d-]+)", text)
    rows = []
    # record is W-L, or W-L-T when there were ties
    for m in re.finditer(r"^\|\s*(\d+)\s*\|\s*\*\*(.+?)\*\*\s*\|\s*([\d.]+)%\s*\|\s*([\d.]+)%\s*\|\s*(\d+)-(\d+)(?:-\d+)?\s*\|",
                         text, re.M):
        rows.append(IndexRow(int(m.group(1)), m.group(2), float(m.group(3)) / 100, float(m.group(4)) / 100,
                             int(m.group(5)), int(m.group(6))))
    n_table = len(re.findall(r"^\|\s*\d+\s*\|\s*\*\*.+?\*\*\s*\|.*\[View\]", text, re.M))
    if not rows or not code or len(rows) != n_table:
        raise PikalyticsError(f"unrecognised format index: parsed {len(rows)} of {n_table} table rows "
                              "(layout changed?)")
    return FormatIndex(code.group(1), name.group(1).strip() if name else code.group(1),
                       upd.group(1) if upd else "", rows, _team_formes(text))


def _parse_spread(text: str) -> tuple[str, tuple[int, ...], float] | None:
    ladder = re.search(r"\*\*Top on ladder\*\*:\s*(.+)", text)
    nature = None
    evs: list[int] | None = None
    prob = None
    if ladder:
        line = ladder.group(1)
        if m := re.search(r"(\w+) nature", line):
            nature = m.group(1)
        pts = {m.group(2): int(m.group(1)) for m in re.finditer(r"(\d+) (HP|Atk|Def|SpA|SpD|Spe)\b", line)}
        if pts:
            evs = [pts.get(k, 0) for k in _STAT_ORDER]
        if m := re.search(r"SP spread \(([\d.]+)%\)", line):
            prob = float(m.group(1)) / 100
    if evs is None:     # the FAQ carries the numeric form `32/0/14/0/20/0`
        if m := re.search(r"`(\d+(?:/\d+){5})`", text):
            evs = [int(x) for x in m.group(1).split("/")]
            if m2 := re.search(r"accounts for ([\d.]+)% of", text):
                prob = float(m2.group(1)) / 100
    if not (nature and evs and prob) or max(evs) > 32 or sum(evs) > 66:
        return None
    return nature, tuple(evs), prob


def parse_species(text: str, fetched: str = "") -> SpeciesPage:
    title = re.match(r"#\s*(.+?) - Best ", text)
    fmt = re.search(r"`(gen9[a-z0-9]+|champions[a-z0-9]+)`", _info(text, "Format"))
    if not (title and fmt):
        raise PikalyticsError("unrecognised species page (layout changed?)")
    rec = re.match(r"(\d+)-(\d+)", _info(text, "Record"))
    games = int(rec.group(1)) + int(rec.group(2)) if rec else 0
    usage = _pct(_info(text, "Usage")) or 0.0

    def table(title: str, ident: bool) -> dict:
        return {(to_id(n) if ident else n): p for n, p in _bullets(_section(text, title)) if p > 0}

    return SpeciesPage(
        name=title.group(1).strip(), format=fmt.group(1), data_updated=_info(text, "Data Updated"),
        usage=usage, games=games, moves=table("Common Moves", True), abilities=table("Common Abilities", True),
        items=table("Common Items", True), teammates=table("Common Teammates", False),
        top_spread=_parse_spread(text), team_formes=_team_formes(text), fetched=fetched)


# ---- Mega stone -> forme -------------------------------------------------------------

def make_stone_map(dex=None, fallback: UsageStats | None = None, vocab=()):
    """Returns (fn(item_id, species_name) -> Mega forme name | None, description).

    Order: the dex (authoritative), Smogon's Mega entries, Mega names seen on Pikalytics' own
    featured teams (`vocab`, e.g. Tatsugiri-Curly-Mega), then a naming guess."""
    if dex is not None and getattr(dex, "items", None):
        # a stone can serve several base formes (Tatsugirinite: Curly/Droopy/Stretchy), so pick the
        # Mega of the page's own species; dex.stone_to_mega keeps only the last one
        stones = {i["id"]: dict(i["megaStone"]) for i in dex.items.values() if i.get("megaStone")}

        def from_dex(item: str, species: str) -> str | None:
            m = stones.get(item)
            if not m:
                return None
            return m.get(species) or next(iter(m.values()))
        return from_dex, "dex"
    derived = {}
    for name, u in (fallback.species.items() if fallback else ()):
        if _MEGA_RE.search(name) and u.items:
            top, p = next(iter(u.items.items()))
            if p > 0.9:
                derived[top] = name

    def heuristic(item: str, species: str) -> str | None:
        if item in derived:
            return derived[item]
        m = re.fullmatch(r"(.+?)ite([xyz])?", item)
        if not m or m.group(1)[:4] != to_id(species)[:4]:
            return None
        head = species.split("-")[0]
        seen = [f for f in vocab if _MEGA_RE.search(f) and f.split("-")[0] == head
                and (not m.group(2) or f.endswith(f"-Mega-{m.group(2).upper()}"))]
        if len(seen) == 1:
            return seen[0]
        guess = f"{head}-Mega" + (f"-{m.group(2).upper()}" if m.group(2) else "")
        heuristic.guessed.add(guess)      # ambiguous or unseen: the pool drops it if the dex has no such forme
        return guess

    heuristic.guessed = set()

    return heuristic, ("smogon-derived + team-list names + guess" if derived else "team-list names + guess")


# ---- assembly ------------------------------------------------------------------------

def attribution(prov: dict) -> str:
    if prov.get("source") == "hybrid":
        n = prov.get("source_counts", {})
        so = prov.get("smogon_only", {})
        return (f"According to Pikalytics ({prov['format_name']}, data updated {prov['data_updated']}, "
                f"fetched {prov['fetched']}) for its top 50 species and newcomers; the other "
                f"{so.get('formes', 0)} formes are Smogon {so.get('smogon')} data with usage scaled "
                f"x{so.get('usage_scale', 1):.3f} to sit below Pikalytics' #50; spreads, pairwise teammates "
                f"and checks also fall back to Smogon ({', '.join(f'{v} {k}' for k, v in n.items())})")
    if prov.get("source") != "pikalytics":
        return prov.get("attribution", "")
    fb = prov.get("fallback")
    return (f"According to Pikalytics ({prov['format_name']}, data updated {prov['data_updated']}, "
            f"fetched {prov['fetched']})" + (f"; spreads, pairwise teammates and checks fall back to Smogon {fb}"
                                              if fb else ""))


def fetch_all(client: Client, fmt: str, only=None) -> tuple[FormatIndex, dict[str, SpeciesPage], list[str]]:
    index = parse_index(client.index(fmt).text)
    pages: dict[str, SpeciesPage] = {}
    missing: list[str] = []
    for row in index.rows[:TOP_N]:
        if only is not None and row.name not in only:
            continue
        try:
            pg = client.species(fmt, row.name)
            pages[row.name] = parse_species(pg.text, pg.fetched)
            pages[row.name].usage = row.usage      # the index has 2 decimals; species pages round to whole %
        except PikalyticsError:
            missing.append(row.name)
    return index, pages, missing


def _norm(d: dict[str, float]) -> dict[str, float]:
    return dict(sorted(d.items(), key=lambda kv: -kv[1]))


def assemble(spec: FormatSpec, index: FormatIndex, pages: dict[str, SpeciesPage], missing: list[str],
             fallback: UsageStats | None, stone_map, stone_desc: str,
             outside_top50: frozenset[str] = frozenset()) -> UsageStats:
    # 1. forme split per species: {forme: (share of the species, stone id | None)}
    splits: dict[str, dict[str, tuple[float, str | None]]] = {}
    for name, pg in pages.items():
        megas = {}
        for item, p in pg.items.items():
            forme = stone_map(item, name)
            if forme:
                megas[forme] = (p, item)
        base_share = max(0.0, 1.0 - sum(p for p, _ in megas.values()))
        splits[name] = {name: (base_share, None), **megas}

    def teammate_probs(page: SpeciesPage) -> dict[str, float]:
        """Species-level teammate % -> forme-level, splitting a partner by its own Mega share."""
        out: dict[str, float] = {}
        for t, p in page.teammates.items():
            for forme, (share, _) in splits.get(t, {t: (1.0, None)}).items():
                if share > 0:
                    out[forme] = p * share
        return out

    entries: dict[str, SpeciesUsage] = {}
    counts: dict[str, dict[str, int]] = {k: {} for k in ("species", "moves", "abilities", "items", "spreads", "teammates", "checks")}
    rescaled: set[str] = set()
    fell_back: dict[str, list[str]] = {k: [] for k in ("spreads", "teammates", "checks")}

    def tick(fieldname: str, src: str, forme: str) -> None:
        counts[fieldname][src] = counts[fieldname].get(src, 0) + 1
        if "smogon" in src:
            fell_back[fieldname].append(forme)

    for name, pg in pages.items():
        tm = teammate_probs(pg)
        for forme, (share, stone) in splits[name].items():
            if share <= 0:
                continue
            fb = fallback.get(forme) if fallback else None
            if stone:
                items = {stone: 1.0}
            else:
                rest = {k: v for k, v in pg.items.items() if not stone_map(k, name)}
                tot = sum(rest.values())
                items = _norm({k: v / tot for k, v in rest.items()}) if tot else {}
            moves = dict(pg.moves)
            msum = sum(moves.values())
            if msum < MIN_MOVE_SUM:      # revealed-move rates (ladder data), not P(move in set)
                moves = {k: min(1.0, v * 4.0 / msum) for k, v in moves.items()}
                rescaled.add(name)
            sources = {"species": "pikalytics (outside top 50)" if name in outside_top50 else "pikalytics",
                       "moves": "pikalytics" + (" (rescaled to P(in set))" if name in rescaled else ""),
                       "abilities": "pikalytics (base-forme abilities)" if stone else "pikalytics",
                       "items": "pikalytics"}
            if fb and fb.spreads:
                spreads, sources["spreads"] = dict(fb.spreads), "smogon"
            elif pg.top_spread:
                nature, evs, p = pg.top_spread
                spreads, sources["spreads"] = {Spread(nature, evs): p}, "pikalytics (top spread only)"
            else:
                spreads, sources["spreads"] = {}, "none"
            teammates = dict(fb.teammates) if fb else {}
            teammates.update(tm)
            sources["teammates"] = "pikalytics (top 6) over smogon" if fb and fb.teammates else "pikalytics (top 6 only)"
            checks, sources["checks"] = (dict(fb.checks), "smogon") if fb and fb.checks else ({}, "none")
            for k, v in sources.items():
                tick(k, v, forme)
            entries[forme] = SpeciesUsage(
                name=forme, usage=pg.usage * share, raw_count=int(pg.games * share), weight=1.0,
                abilities=_norm(dict(pg.abilities)), items=items, moves=_norm(moves),
                spreads=dict(sorted(spreads.items(), key=lambda kv: -kv[1])), teammates=_norm(teammates),
                checks=checks, field_sources=sources)
    ordered = dict(sorted(entries.items(), key=lambda kv: -kv[1].usage))
    top = index.rows[0]
    fetched = sorted(p.fetched[:10] for p in pages.values() if p.fetched)
    prov = {
        "source": "pikalytics", "format": index.format, "format_name": index.format_name,
        "data_updated": index.data_updated,
        "fetched": fetched[0] if fetched and fetched[0] == fetched[-1] else
        (f"{fetched[0]}..{fetched[-1]}" if fetched else "unknown"),
        "species_pages": len(pages), "formes": len(ordered), "missing_pages": missing, "guessed_mega_formes": sorted(getattr(stone_map, "guessed", ())),
        "moves_rescaled": sorted(rescaled),
        "fallback": str(spec.stats) if fallback else None, "stone_map": stone_desc,
        "field_sources": counts, "fell_back_to_smogon": {k: sorted(v) for k, v in fell_back.items()},
        "not_available": ["tera types (n/a in Champions)", "ev spread distribution", "pairwise teammates",
                          "checks and counters", "species outside the top 50"],
    }
    prov["attribution"] = attribution(prov)
    n_battles = int((top.wins + top.losses) / top.usage) if top.usage else 0
    return UsageStats(spec.stats, n_battles, ordered, prov)


HYBRID_HEADROOM = 0.9    # Smogon-only species are scaled to at most this fraction of Pikalytics' #50 usage


def newcomer_species(index: FormatIndex, pages: dict[str, SpeciesPage], smogon: UsageStats | None) -> list[str]:
    """Species Pikalytics shows on its featured teams that are neither in its top 50 nor in Smogon's
    stats (e.g. Regirock in Reg M-D): the regulation's newcomers below the top-50 cut."""
    heads = {n.split("-")[0] for n in pages} | {r.name.split("-")[0] for r in index.rows}
    heads |= {f.split("-")[0] for f in (smogon.species if smogon else ())}
    seen = set(index.team_formes).union(*(p.team_formes for p in pages.values()))
    return sorted({_MEGA_RE.sub("", f) for f in seen if _MEGA_RE.sub("", f).split("-")[0] not in heads})


def merge_hybrid(stats: UsageStats, smogon: UsageStats, index: FormatIndex, covered: set[str]) -> UsageStats:
    """Add Smogon entries Pikalytics lacks, with usage scaled below Pikalytics' #50 species.

    * species Pikalytics did not cover: every Smogon forme, at its own data;
    * species Pikalytics did cover: only Smogon *Mega* formes missing from Pikalytics' stone split (its
      species page lists just the top 10 items, so a rarely held stone is absent). Same scale, so each
      sits far below the species' own Pikalytics formes."""
    from dataclasses import replace
    from .statscompare import species_of
    rest: dict[str, SpeciesUsage] = {}
    mega_fill: set[str] = set()
    for f, u in smogon.species.items():
        if species_of(f, covered) not in covered:
            rest[f] = u
        elif _MEGA_RE.search(f) and f not in stats.species:
            rest[f] = u
            mega_fill.add(f)
    n50 = min(len(index.rows), TOP_N)
    cap = index.rows[n50 - 1].usage
    top = max((u.usage for u in rest.values()), default=0.0)
    k = min(1.0, HYBRID_HEADROOM * cap / top) if top else 1.0
    label = f"smogon M-C (usage x{k:.3f}, below Pikalytics #{n50})"
    fill_label = f"smogon M-C (usage x{k:.3f}, Mega missing from Pikalytics' stone split)"
    smogon_fields = {x: "smogon" for x in ("moves", "abilities", "items", "spreads", "teammates", "checks")}
    merged = dict(stats.species)
    for f, u in rest.items():
        merged[f] = replace(u, usage=u.usage * k,
                            field_sources=smogon_fields | {"species": fill_label if f in mega_fill else label})
    ordered = dict(sorted(merged.items(), key=lambda kv: -kv[1].usage))
    species_sources = {f: u.field_sources.get("species", "smogon") for f, u in ordered.items()}
    counts: dict[str, int] = {}
    for v in species_sources.values():
        key = v.split(" (usage")[0]
        counts[key] = counts.get(key, 0) + 1
    prov = dict(stats.provenance)
    prov.update(source="hybrid", formes=len(ordered), species_sources=species_sources, source_counts=counts,
                smogon_only={"formes": len(rest), "usage_scale": k, "pikalytics_rank_cap_usage": cap,
                             "smogon": str(smogon.source), "mega_fill": sorted(mega_fill)})
    prov["attribution"] = attribution(prov)
    return UsageStats(stats.source, stats.n_battles, ordered, prov)


def load(spec: FormatSpec, *, client: Client | None = None, dex=None, only=None, hybrid: bool = False) -> UsageStats:
    """Forme-level UsageStats for spec.pikalytics_format with Smogon filling the gaps.

    hybrid=True also fetches the newcomer species Pikalytics lists below its top 50 and keeps every
    other Smogon entry in the pool at its own data, scaled below Pikalytics' #50."""
    fmt = spec.pikalytics_format
    client = client or Client()
    index, pages, missing = fetch_all(client, fmt, only)
    try:
        fallback = UsageStats.load(spec.stats)
    except Exception:       # offline / unpublished month: run on Pikalytics alone, and say so
        fallback = None
    if dex is None:
        try:
            from .dex import Dex
            dex = Dex.load(spec.sim_format)
        except Exception:
            dex = None
    outside: set[str] = set()
    if hybrid and only is None:
        cap = index.rows[min(len(index.rows), TOP_N) - 1].usage
        for name in newcomer_species(index, pages, fallback):
            try:
                raw = client.species(fmt, name)
                pg = parse_species(raw.text, raw.fetched)
            except PikalyticsError:
                missing.append(name)
                continue
            pg.usage = min(pg.usage or 0.001, HYBRID_HEADROOM * cap)    # page usage is whole-percent; stay below #50
            pages[name] = pg
            outside.add(name)
    vocab = set(index.team_formes).union(*(p.team_formes for p in pages.values()))
    stone_map, desc = make_stone_map(dex, fallback, vocab)
    stats = assemble(spec, index, pages, missing, fallback, stone_map, desc, frozenset(outside))
    if hybrid and fallback is not None:
        stats = merge_hybrid(stats, fallback, index, set(pages))
    elif hybrid:
        stats.provenance["note"] = "hybrid requested but the Smogon fallback was unavailable: Pikalytics only"
    return stats
