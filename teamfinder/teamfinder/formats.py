"""Format registry: which Showdown format to simulate, and which Smogon stats feed it.

The simulated format and the stats source are independent: Reg M-D has no published
stats yet, so it reads Reg M-C stats by default.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

DEFAULT_MONTH = "2026-11"
DEFAULT_CUTOFF = 1630
CUTOFFS = (0, 1500, 1630, 1760)


@dataclass(frozen=True)
class StatsSource:
    format: str                    # Smogon metagame id, e.g. gen9championsvgc2026regmc
    month: str = DEFAULT_MONTH     # YYYY-MM
    cutoff: int = DEFAULT_CUTOFF   # rating cutoff (0 / 1500 / 1630 / 1760)

    @property
    def url(self) -> str:
        return f"https://www.smogon.com/stats/{self.month}/chaos/{self.format}-{self.cutoff}.json"

    def __str__(self) -> str:
        return f"{self.format} {self.month} @{self.cutoff}"


@dataclass(frozen=True)
class FormatSpec:
    key: str                # short name used on the CLI, e.g. "doubles-md"
    sim_format: str         # Showdown format id
    regulation: str         # "M-C", "M-D", ...
    game_type: str          # "doubles" | "singles"
    stats: StatsSource

    def with_stats(self, month: str | None = None, cutoff: int | None = None,
                   stats_format: str | None = None) -> "FormatSpec":
        s = self.stats
        return replace(self, stats=StatsSource(stats_format or s.format, month or s.month,
                                               s.cutoff if cutoff is None else cutoff))


_VGC_MC = "gen9championsvgc2026regmc"
_BSS_MC = "gen9championsbssregmc"

FORMATS: dict[str, FormatSpec] = {
    f.key: f for f in (
        FormatSpec("doubles-md", "gen9championsvgc2026regmd", "M-D", "doubles", StatsSource(_VGC_MC)),
        FormatSpec("doubles-mc", _VGC_MC, "M-C", "doubles", StatsSource(_VGC_MC)),
        FormatSpec("singles-md", "gen9championsbssregmd", "M-D", "singles", StatsSource(_BSS_MC)),
        FormatSpec("singles-mc", _BSS_MC, "M-C", "singles", StatsSource(_BSS_MC)),
    )
}
DEFAULT_FORMAT = "doubles-md"


def get_format(key_or_id: str) -> FormatSpec:
    if key_or_id in FORMATS:
        return FORMATS[key_or_id]
    for f in FORMATS.values():
        if f.sim_format == key_or_id:
            return f
    raise KeyError(f"Unknown format {key_or_id!r}; known: {', '.join(FORMATS)}")
