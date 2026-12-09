"""Does the bot find the user's Pest Control lines, and does closing the team sheets move them?

Plays Pest Control against the 12 Battle Lab teams and counts, from the raw battle logs:

- Empoleon leads when the foe's lead has an Intimidate user, and when it does not (the user's habit: lead Empoleon
  into Intimidate so Competitive turns the drop into +2 Sp. Atk);
- Tsareena starts in the back when the foe's lead has a Fake Out user (it is the hard-switch answer);
- Tsareena switched in on turn 1 against a Fake Out lead (blocks it *before* it lands);
- Competitive activations (Empoleon got the boost) per game.

    python benchmarks/pest_lines.py [games per opponent]   -> benchmarks/calibration/pest_lines.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from teamfinder import benchmark                       # noqa: E402
from teamfinder.battle import policy_context           # noqa: E402
from teamfinder.cli import DEFAULT_TEAMS, _spec        # noqa: E402
from teamfinder.dex import to_id                       # noqa: E402
from teamfinder.exploitcheck import collect_logs       # noqa: E402
from teamfinder.teams import TeamFile                  # noqa: E402

OUT = HERE / "calibration" / "pest_lines.json"
CONFIGS = [("greedy", "open"), ("greedy", "closed"), ("search-d1", "open"), ("search-d1", "closed")]


def analyse(g, own_role: str) -> dict:
    """Leads, turn-1 switches and Competitive activations of one game, from the raw protocol."""
    foe_role = "p2" if own_role == "p1" else "p1"
    leads = {own_role: [], foe_role: []}
    turn = 0
    t1_switch_in = []
    competitive = False
    for m in g.log:
        kind = m[1] if len(m) > 1 else ""
        if kind == "turn":
            turn = int(m[2])
        elif kind in ("switch", "drag") and len(m) > 3:
            role = m[2][:2]
            species = m[3].split(",")[0]
            if turn == 0 and len(leads.get(role, [])) < 2:
                leads[role].append(species)
            elif turn == 1 and role == own_role:
                t1_switch_in.append(species)
        elif kind == "-ability" and len(m) > 3 and m[2].startswith(own_role) and m[3] == "Competitive":
            competitive = True                  # "|-ability|p1a: Empoleon|Competitive|boost", then "|-boost|...|spa|2"
    return {"own_lead": leads[own_role], "foe_lead": leads[foe_role], "t1_switch_in": t1_switch_in,
            "competitive": competitive}


def foe_has(team, species_list: list[str], what: str) -> bool:
    by = {to_id(s.species): s for s in team.sets}
    for sp in species_list:
        s = by.get(to_id(sp)) or next((v for k, v in by.items() if to_id(sp).startswith(k)), None)
        if s is None:
            continue
        if what == "intimidate" and to_id(s.ability or "") == "intimidate":
            return True
        if what == "fakeout" and "fakeout" in [to_id(m) for m in s.moves]:
            return True
    return False


def rate(num: int, den: int) -> str:
    return f"{num}/{den} ({num / den:.0%})" if den else "n/a"


def main() -> None:
    games = int(sys.argv[1]) if len(sys.argv) > 1 else 25
    a = SimpleNamespace(config=None, format="doubles-mc", month=None, cutoff=None, stats_format=None,
                        stats_source=None)
    spec = _spec(a)
    ctx = policy_context(spec)
    team = TeamFile.load(DEFAULT_TEAMS).get("Pest Control")
    opps, _ = benchmark.load_pool()
    out = {}
    for policy, sheets in CONFIGS:
        logs = collect_logs(spec, ctx, team, opps, games=games, opponent_policy=policy, policy=policy, sheets=sheets)
        c = dict(n=0, wins=0, intim=0, empo_in_intim=0, no_intim=0, empo_in_no=0, fo=0, tsa_back_fo=0,
                 tsa_lead_fo=0, tsa_t1=0, comp=0)
        for g in logs:
            r = analyse(g, g.role)
            c["n"] += 1
            c["wins"] += g.won
            c["comp"] += r["competitive"]
            intim = foe_has(g.opponent, r["foe_lead"], "intimidate")
            fo = foe_has(g.opponent, r["foe_lead"], "fakeout")
            has_e = "Empoleon" in r["own_lead"]
            c["intim"] += intim
            c["empo_in_intim"] += intim and has_e
            c["no_intim"] += not intim
            c["empo_in_no"] += (not intim) and has_e
            c["fo"] += fo
            c["tsa_lead_fo"] += fo and "Tsareena" in r["own_lead"]
            c["tsa_back_fo"] += fo and "Tsareena" not in r["own_lead"]
            c["tsa_t1"] += fo and "Tsareena" in r["t1_switch_in"]
        out[f"{policy}|{sheets}"] = c
        print(f"\n{policy}, {sheets} sheets: {c['n']} games, win {rate(c['wins'], c['n'])}")
        print(f"  Empoleon leads into an Intimidate lead : {rate(c['empo_in_intim'], c['intim'])}"
              f"   (vs {rate(c['empo_in_no'], c['no_intim'])} otherwise)")
        print(f"  Tsareena in the lead vs a Fake Out lead : {rate(c['tsa_lead_fo'], c['fo'])}")
        print(f"  Tsareena switched in on turn 1 vs Fake Out lead: {rate(c['tsa_t1'], c['fo'])}")
        print(f"  Empoleon got the Competitive boost       : {rate(c['comp'], c['n'])}")
    OUT.write_text(json.dumps({"games_per_opponent": games, "configs": out}, indent=2), encoding="utf-8")
    print(f"\nsaved {OUT}")


if __name__ == "__main__":
    main()
