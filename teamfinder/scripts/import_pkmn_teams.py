"""Import pkmn/teams (vendor/pkmn-teams) as opponents. Writes benchmarks/pkmn_teams/{teams.json.gz,import_report.json,pools.json}."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teamfinder import pkmnteams as P

if __name__ == "__main__":
    teams, report = P.import_all()
    pools = P.build_pools(teams, report)
    P.save(teams, report, pools)
    print("source", report["source"])
    for f, i in report["folders"].items():
        print(f"{f:34} files {i['files']:5}  parse errors {len(i['parse_errors'])}  ev-scale warnings {i['ev_scale_warnings']}  not-6-sets {i['not_6_sets']}"
              + (f"  own-format valid {i['valid']} invalid {len(i['invalid'])}" if "valid" in i else ""))
    for p, r in report["pools"].items():
        print(p, r["target"], "unique valid", r["unique_valid"], "failures", r["failure_count"], r["per_folder"])
        print("   held-out", pools[p]["size"], pools[p]["held_out_by_source_regulation"])
