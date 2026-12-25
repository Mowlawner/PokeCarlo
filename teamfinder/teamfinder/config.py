"""Run configuration: one composable description of format, stats source and modes.

Example (TOML):

    format = "doubles-md"            # doubles-md | doubles-mc | singles-md | singles-mc
    stats_source = "smogon"          # smogon | pikalytics (Smogon fills what Pikalytics lacks;
                                     # singles have no Pikalytics data and stay on Smogon)

    [stats]                          # optional overrides of the format's stats source
    month = "2026-11"
    cutoff = 1630

    [pool]
    include_unused = false           # also allow legal species with no usage data

    [generation]
    seed = 0
    prior_free_rate = 0.2            # share of resampling that ignores the usage prior

    [constraints]                    # any field of teamfinder.constraints.Constraints
    exclude_top_n = 10
    allowed_types = ["Normal"]
    type_forme = "base"
    build_around = ["Tyranitar", "Sand/Excadrill"]   # species, Team/Species from the team file, or set text
    min_megas = 2

Every mode is just a constraint field, so modes compose: a TOML file plus CLI flags are
merged with `Constraints.merge` (the result is at least as strict as each).
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .constraints import NO_CONSTRAINTS, Constraints, constraints_from_dict
from .formats import DEFAULT_FORMAT, STATS_SOURCES, FormatSpec, get_format
from .teams import PokemonSet, TeamFile, parse_set


class ConfigError(ValueError):
    pass


def resolve_build_around(entries, team_file: TeamFile | None) -> tuple[str | PokemonSet, ...]:
    """Species names stay names; 'Team/Species' pulls that full set from the team file;
    multi-line strings are parsed as Showdown set exports."""
    out: list[str | PokemonSet] = []
    for e in entries:
        if isinstance(e, PokemonSet):
            out.append(e)
        elif "\n" in e:
            out.append(parse_set(e))
        elif "/" in e:
            team_name, _, species = e.rpartition("/")
            if team_file is None:
                raise ConfigError(f"build_around {e!r} refers to a team, but no team file was given")
            team = team_file.get(team_name)
            hit = [s for s in team.sets if s.species.lower() == species.lower()
                   or s.species.lower().startswith(species.lower())]
            if not hit:
                raise ConfigError(f"{species!r} not found in team {team_name!r}")
            out.append(hit[0])
        else:
            out.append(e)
    return tuple(out)


@dataclass(frozen=True)
class RunConfig:
    format: str = DEFAULT_FORMAT
    month: str | None = None
    cutoff: int | None = None
    stats_format: str | None = None
    stats_source: str = "smogon"
    constraints: Constraints = NO_CONSTRAINTS
    include_unused: bool = False
    prior_free_rate: float = 0.2
    rb_sets: bool = False                 # dex-only species take their sets from Showdown random-battle sets
    usage_free: bool = False              # no usage stats at all: every legal forme is a dex candidate (with rb_sets: random-battle sets)
    species_prior: str = "usage"          # "usage" | "even" (every legal species equally likely)
    sane_sets: bool = False               # prior-free draws pick species only; sets keep the sensible priors
    seed: int = 0
    source: str = field(default="defaults", compare=False)

    @property
    def spec(self) -> FormatSpec:
        return get_format(self.format).with_stats(self.month, self.cutoff, self.stats_format, self.stats_source)

    @classmethod
    def from_dict(cls, d: dict, team_file: TeamFile | None = None, source: str = "dict") -> "RunConfig":
        known = {"format", "stats_source", "stats", "pool", "generation", "constraints"}
        bad = set(d) - known
        if bad:
            raise ConfigError(f"unknown config sections/keys: {sorted(bad)}")
        stats = d.get("stats", {})
        pool = d.get("pool", {})
        gen = d.get("generation", {})
        cons = dict(d.get("constraints", {}))
        if "build_around" in cons:
            cons["build_around"] = resolve_build_around(cons["build_around"], team_file)
        for section, allowed in (("stats", {"month", "cutoff", "format"}), ("pool", {"include_unused", "rb_sets", "usage_free"}),
                                 ("generation", {"seed", "prior_free_rate", "species_prior", "sane_sets"})):
            extra = set(d.get(section, {})) - allowed
            if extra:
                raise ConfigError(f"unknown keys in [{section}]: {sorted(extra)}")
        fmt = d.get("format", DEFAULT_FORMAT)
        get_format(fmt)   # validate early
        src = d.get("stats_source", "smogon")
        if src not in STATS_SOURCES:
            raise ConfigError(f"stats_source must be one of {STATS_SOURCES}, got {src!r}")
        rate = float(gen.get("prior_free_rate", 0.2))
        if not 0 <= rate <= 1:
            raise ConfigError("prior_free_rate must be in [0, 1]")
        prior = str(gen.get("species_prior", "usage"))
        if prior not in ("usage", "even"):
            raise ConfigError("species_prior must be 'usage' or 'even'")
        return cls(format=fmt, month=stats.get("month"), cutoff=stats.get("cutoff"),
                   stats_format=stats.get("format"), stats_source=src, constraints=constraints_from_dict(cons),
                   include_unused=bool(pool.get("include_unused", False)), prior_free_rate=rate,
                   rb_sets=bool(pool.get("rb_sets", False)), usage_free=bool(pool.get("usage_free", False)), species_prior=prior,
                   sane_sets=bool(gen.get("sane_sets", False)), seed=int(gen.get("seed", 0)), source=source)

    @classmethod
    def load(cls, path: str | Path, team_file: TeamFile | None = None) -> "RunConfig":
        p = Path(path)
        with p.open("rb") as fh:
            return cls.from_dict(tomllib.load(fh), team_file, source=str(p))

    def with_constraints(self, extra: Constraints) -> "RunConfig":
        from dataclasses import replace
        return replace(self, constraints=self.constraints.merge(extra))
