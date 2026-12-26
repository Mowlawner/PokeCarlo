"""Which opponent member carries each reported move: a move's appearances must equal its carrier's brought count in each
of the three reports (one carrier) or the sum of its carriers' (two). Prints per opponent move -> candidate carriers."""
import itertools, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from teamfinder import labreport          # noqa: E402
from teamfinder.dex import to_id          # noqa: E402

REPORTS = sorted((Path(__file__).resolve().parents[2] / "data" / "lab-md").glob("*.md"))
TOL = 1


def carriers() -> dict:
    reps = [labreport.parse_file(p) for p in REPORTS]
    out = {}
    for name in reps[0]["opponents"]:
        ops = [r["opponents"][name] for r in reps]
        roster = ops[0]["roster"]
        moves = sorted(set().union(*(o["opp_moves"] for o in ops)))
        res = {}
        for mv in moves:
            app = [o["opp_moves"].get(mv, {}).get("appearances") for o in ops]
            fits = []
            for k in (1, 2):
                for combo in itertools.combinations(roster, k):
                    ok = True
                    for o, a in zip(ops, app):
                        if a is None:
                            continue
                        b = sum(o["opp"].get(m, {}).get("brought", 0) for m in combo)
                        if abs(a - b) > TOL:
                            ok = False
                    if ok:
                        fits.append(list(combo))
                if fits:
                    break
            res[to_id(mv)] = {"move": mv, "appearances": app, "carriers": fits}
        out[name] = res
    return out


if __name__ == "__main__":
    c = carriers()
    for name, res in c.items():
        print(f"== {name}")
        for mid, r in res.items():
            print(f"   {r['move']:18} app {r['appearances']}  -> {r['carriers'][:4]}")
