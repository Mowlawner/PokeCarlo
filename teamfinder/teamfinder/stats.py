"""Smogon usage stats ("chaos" JSON) for a format / month / rating cutoff.

Everything is normalised to probabilities per species:
  abilities/items/spreads: P(value | species), each sums to ~1
  moves:                   P(move in moveset | species), sums to ~4
  teammates:               P(teammate on team | species)
Keys stay in Smogon's form: species/teammates by forme name (Megas appear as their
Mega forme, e.g. "Tyranitar-Mega" holding Tyranitarite), abilities/items/moves as ids.
"""

from __future__ import annotations

import datetime
import json
import re
import ssl
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from . import showdown
from .formats import StatsSource

_STATS = ("hp", "atk", "def", "spa", "spd", "spe")


def _fetch(url: str, timeout: float = 60) -> bytes:
    try:  # python.org macOS builds ship without a CA bundle; prefer certifi when present
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    with urllib.request.urlopen(url, timeout=timeout, context=ctx) as resp:
        return resp.read()


@dataclass(frozen=True)
class Spread:
    nature: str
    evs: tuple[int, ...]    # stat points

    @classmethod
    def parse(cls, s: str) -> "Spread":
        nature, nums = s.split(":")
        return cls(nature, tuple(int(x) for x in nums.split("/")))

    def __str__(self) -> str:
        return f"{self.nature}:{'/'.join(map(str, self.evs))}"


@dataclass
class SpeciesUsage:
    name: str                       # Smogon forme name
    usage: float                    # share of teams containing it
    raw_count: int
    weight: float                   # total (rating-weighted) set weight
    abilities: dict[str, float]
    items: dict[str, float]
    moves: dict[str, float]
    spreads: dict[Spread, float]
    teammates: dict[str, float]
    checks: dict[str, float]        # opponent -> estimated P(that opponent beats this)
    field_sources: dict[str, str] = field(default_factory=dict)   # field -> where it came from (see pikalytics.py)

    @classmethod
    def from_chaos(cls, name: str, d: dict) -> "SpeciesUsage":
        total = sum(d["Abilities"].values()) or 1.0

        def norm(table: dict) -> dict:
            out = {k: v / total for k, v in table.items() if k and v > 0}
            return dict(sorted(out.items(), key=lambda kv: -kv[1]))

        spreads: dict[Spread, float] = {}
        for s, w in d["Spreads"].items():
            try:
                sp = Spread.parse(s)
            except ValueError:
                continue
            spreads[sp] = spreads.get(sp, 0.0) + w / total
        checks = {k: v["p"] for k, v in d.get("Checks and Counters", {}).items() if isinstance(v, dict)}
        return cls(
            name=name, usage=d["usage"], raw_count=int(d["Raw count"]), weight=total,
            abilities=norm(d["Abilities"]), items=norm(d["Items"]), moves=norm(d["Moves"]),
            spreads=dict(sorted(spreads.items(), key=lambda kv: -kv[1])),
            teammates=norm(d["Teammates"]), checks=checks,
        )


@dataclass
class UsageStats:
    source: StatsSource
    n_battles: int
    species: dict[str, SpeciesUsage]     # by Smogon forme name, sorted by usage desc
    provenance: dict = field(default_factory=dict)   # which source/date/fields; recorded in run results

    def ranked(self) -> list[SpeciesUsage]:
        return list(self.species.values())

    def get(self, name: str) -> SpeciesUsage | None:
        return self.species.get(name)

    @classmethod
    def from_chaos(cls, source: StatsSource, raw: dict) -> "UsageStats":
        entries = [SpeciesUsage.from_chaos(k, v) for k, v in raw["data"].items()]
        entries.sort(key=lambda e: -e.usage)
        return cls(source, int(raw["info"].get("number of battles", 0)), {e.name: e for e in entries})

    @classmethod
    def load(cls, source: StatsSource, cache_dir: Path = showdown.CACHE_DIR) -> "UsageStats":
        path = cache_dir / "stats" / source.month / f"{source.format}-{source.cutoff}.json"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(_fetch(source.url))
        stats = cls.from_chaos(source, json.loads(path.read_text(encoding="utf-8")))
        stats.provenance = {
            "source": "smogon", "format": source.format, "month": source.month, "cutoff": source.cutoff,
            "url": source.url,
            "fetched": datetime.date.fromtimestamp(path.stat().st_mtime).isoformat(),
            "attribution": f"Smogon usage stats, {source}",
        }
        return stats


def list_stats_formats(month: str, contains: str = "champions") -> list[str]:
    """Metagame ids with chaos stats for a month (network)."""
    html = _fetch(f"https://www.smogon.com/stats/{month}/chaos/", timeout=30).decode()
    names = {m.group(1) for m in re.finditer(r'href="([a-z0-9]+)-\d+\.json"', html)}
    return sorted(n for n in names if contains in n)


_load_cache: dict = {}


def cite(prov: dict) -> str:
    """One line saying where the numbers came from (Pikalytics requires attribution + format)."""
    if prov.get("source") in ("pikalytics", "hybrid"):
        from .pikalytics import attribution
        return "stats: " + attribution(prov)
    note = f" ({prov['note']})" if prov.get("note") else ""
    return f"stats: {prov.get('attribution', 'smogon')}, fetched {prov.get('fetched', '?')}{note}"


def stats_record(spec) -> dict:
    """What a run used: source, dates, and which fields came from where. Saved with run results."""
    prov = load_usage(spec).provenance
    return {"stats_source": spec.stats_source, "provenance": prov, "citation": cite(prov)}


def load_usage(spec, *, client=None, dex=None) -> UsageStats:
    """Usage stats for a FormatSpec from its configured source.

    "smogon" loads the chaos file; "pikalytics" builds forme-level stats from Pikalytics'
    markdown pages (cached on disk) with Smogon filling what it lacks. Formats Pikalytics has
    no data for (singles) stay on Smogon, and the provenance says so. In-process memoised,
    since every pool / worker asks for the same thing."""
    key = (spec.sim_format, spec.stats, spec.stats_source)
    if client is None and dex is None and key in _load_cache:
        return _load_cache[key]
    if spec.stats_source in ("pikalytics", "hybrid") and spec.pikalytics_format:
        from . import pikalytics
        stats = pikalytics.load(spec, client=client, dex=dex, hybrid=spec.stats_source == "hybrid")
    else:
        stats = UsageStats.load(spec.stats)
        if spec.stats_source != "smogon":
            stats.provenance["requested_source"] = spec.stats_source
            stats.provenance["note"] = ("Pikalytics has no data for this format "
                                        "(BSS only exists for Reg M-A); using Smogon")
    if client is None and dex is None:
        _load_cache[key] = stats
    return stats


def load_rank_stats(spec, constraints, *, client=None, dex=None):
    """The stats that rank species for `exclude_top_n`: the hybrid Pikalytics source (Pikalytics' own Reg M-D usage,
    Smogon M-C only for species it doesn't cover) when constraints.exclude_rank == "pikalytics", else None (use the
    pool's own stats). Formats without Pikalytics data fall back to the pool's stats."""
    if not constraints.exclude_top_n or constraints.exclude_rank != "pikalytics" or not spec.pikalytics_format:
        return None
    return load_usage(spec.with_stats(source="hybrid"), client=client, dex=dex)
