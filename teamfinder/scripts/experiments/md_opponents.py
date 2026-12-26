"""Build the 2026-12-25 Reg M-D singles opponent pools from usage (teamfinder/mdusage.py).

  md_opponents.py build    # writes benchmarks/singles_md_usage.json: weights table, TRAINING and HELD-OUT teams
  md_opponents.py report   # species frequency per pool vs weight, Mega counts, checks

TRAINING (seed 20261225, 300 teams) is the only pool the search sees. HELD-OUT (seed 20261226, 150 teams) shares no
6-species set with TRAINING and is extended with the 34 real pkmn/teams singles teams (held_out("singles-md")).
"""
from __future__ import annotations

import json, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import battle, pkmnteams, showdown                    # noqa: E402
from teamfinder.formats import get_format                            # noqa: E402
from teamfinder.mdusage import FORMAT, UsageTeamBuilder, build_usage, load_pool  # noqa: E402
from teamfinder.teams import parse_team                               # noqa: E402

MD = Path("benchmarks/sources/singles-usage-reg-md.md")
MC = Path("benchmarks/sources/gen9championsbssregmc-1500-2026-11.json")
OUT = Path("benchmarks/singles_md_usage.json")
N_TRAIN, N_HELD = 300, 150
SEED_TRAIN, SEED_HELD = 20261225, 20261226


def _validator():
    def bad(team):
        return showdown.validate_teams(FORMAT, [team.to_showdown()])[0]
    return bad


def build():
    ctx = battle.policy_context(get_format("singles-md"))
    usage, mc = build_usage(MD, MC, ctx.dex)
    bad = _validator()
    train = [UsageTeamBuilder(usage, mc, ctx.dex, SEED_TRAIN + 0).team(bad, f"md-train-{i:03d}") for i in range(0)]
    tb = UsageTeamBuilder(usage, mc, ctx.dex, SEED_TRAIN)
    train = [tb.team(bad, f"md-train-{i:03d}") for i in range(N_TRAIN)]
    seen = {frozenset(t.species) for t in train}
    hb = UsageTeamBuilder(usage, mc, ctx.dex, SEED_HELD)
    held = []
    while len(held) < N_HELD:
        t = hb.team(bad, f"md-held-{len(held):03d}")
        if frozenset(t.species) not in seen:
            held.append(t); seen.add(frozenset(t.species))
    OUT.write_text(json.dumps({
        "sources": {"md": str(MD), "mc": str(MC)},
        "weights": [{"rank": u.rank, "species": u.species, "weight": u.weight, "source": u.source} for u in usage],
        "train": [{"name": t.name, "team": t.to_showdown()} for t in train],
        "held_out": [{"name": t.name, "team": t.to_showdown()} for t in held]}, indent=1))
    print(f"wrote {OUT}: {len(usage)} species, {len(train)} training, {len(held)} held-out teams")


def load(part: str):
    return load_pool(part)


def heldout_all():
    """Generated held-out teams plus the 34 real pkmn/teams singles teams."""
    return load_pool("held_out", with_real=True)


def report():
    d = json.loads(OUT.read_text())
    w = {e["species"]: e["weight"] for e in d["weights"]}
    tot = sum(w.values())
    for part in ("train", "held_out"):
        teams = load(part)
        c = Counter(s.species for t in teams for s in t.sets)
        megas = Counter(sum(1 for s in t.sets if s.item and s.item.endswith(("ite", "ite X", "ite Y", "ite Z"))) for t in teams)
        print(f"\n{part}: {len(teams)} teams, Mega stones per team {dict(sorted(megas.items()))}, distinct species {len(c)}")
        print("  top 25 species: share of teams (weight share x 6):")
        print("  " + ", ".join(f"{k} {100 * v / len(teams):.0f}% ({600 * w.get(k, 0) / tot:.0f})" for k, v in c.most_common(25)))
    print("\nweights:", ", ".join(f"{e['rank']} {e['species']} {100 * e['weight']:.1f}{'*' if e['source'] == 'mc' else ''}" for e in d["weights"]))


if __name__ == "__main__":
    {"build": build, "report": report}[sys.argv[1]]()
