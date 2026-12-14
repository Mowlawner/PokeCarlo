"""Re-score the Mac no-prior-long island teams and the 11 baseline teams on the pkmn doubles M-C / M-D pools, strong opponents.
Protocol: benchmarks/preregistered/noprior_long_protocol.md

  noprior_long_rescore.py run | analyse"""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.path.insert(0, str(Path(__file__).resolve().parent))
import pkmn_rescore as P                                                         # noqa: E402
from teamfinder import battle, pkmnteams, showdown                              # noqa: E402
from teamfinder.evaluate import ResultCache                                     # noqa: E402
from teamfinder.formats import get_format                                       # noqa: E402
from teamfinder.teams import TeamFile, parse_team_file                          # noqa: E402

OUT = Path("data/runs/noprior_long_rescore.json")
TEAMS_FILE = Path("benchmarks/preregistered/noprior_long_teams.txt")
BASE = P.LEGAL_MC + P.ILLEGAL_MC
MC_ILLEGAL_NEW = ("Island 2 Top 1 (g29-22)", "Island 1 Top 4")        # name prefixes (validator: Cryogonal / Heatran banned)
P.OUT = OUT                                                            # play() writes its results here, not into the baseline file


def new_teams():
    return {f"Mac/{t.name}": t for t in parse_team_file(TEAMS_FILE.read_text())}


def illegal(name):
    return any(m in name for m in MC_ILLEGAL_NEW)


def run():
    showdown.ensure_server()
    tf = TeamFile.load("my_teams.txt"); res = json.loads(OUT.read_text()) if OUT.exists() else {}
    cache = ResultCache(OUT.with_suffix(".sqlite"))
    sp = {k: get_format(k) for k in ("doubles-md", "doubles-mc")}; ctx = {k: battle.policy_context(v) for k, v in sp.items()}
    opp = {p: [t for _, _, t in pkmnteams.held_out(p)] for p in ("doubles-mc", "doubles-md")}
    assert len(opp["doubles-mc"]) == 180 and len(opp["doubles-md"]) == 180
    new = new_teams(); assert len(new) == 7
    jobs = [(n, t, "pkmn-mc") for n, t in new.items()] + [(n, tf.get(n), "pkmn-md") for n in BASE] + [(n, t, "pkmn-md") for n, t in new.items()]
    for n, team, pool in jobs:
        legal_mc = not (n in P.ILLEGAL_MC or (n in new and illegal(n)))
        fmt = "doubles-mc" if (pool == "pkmn-mc" and legal_mc) else "doubles-md"
        pk = "doubles-mc" if pool == "pkmn-mc" else "doubles-md"
        P.play(res, cache, f"{pool}|{n}", sp[fmt], ctx[fmt], opp[pk], team, 4, 1)
    OUT.write_text(json.dumps(res)); analyse(res)


def analyse(res=None):
    res = res or json.loads(OUT.read_text()); base = json.loads(P.GREEDY_OUT.with_name("pkmn_rescore_strong.json").read_text())
    rows = []
    for n in BASE + list(new_teams()):
        is_new = n.startswith("Mac/")
        mc = res[f"pkmn-mc|{n}"] if is_new else base[f"pkmn-mc|{n}"]
        rows.append((n, P.rate(mc["opp"]), P.rate(res[f"pkmn-md|{n}"]["opp"]), n in P.ILLEGAL_MC or (is_new and illegal(n)), is_new))
    rows.sort(key=lambda r: -r[1][0])
    print(f"{'rank':>4} {'team':62} {'M-C pool [95% CI]':20} {'M-D pool [95% CI]':20} flag")
    for i, (n, a, d, ill, is_new) in enumerate(rows, 1):
        flag = ("M-C ILLEGAL (played in M-D rules); " if ill else "") + ("new" if is_new else "baseline")
        print(f"{i:4d} {n[:62]:62} {a[0]:5.1f} [{a[1]:.1f},{a[2]:.1f}]   {d[0]:5.1f} [{d[1]:.1f},{d[2]:.1f}]   {flag}")
    real = dict(P.REAL_LAB); real[[n for n in new_teams() if "with Serperior" in n][0]] = 44.3
    d = {n: a[0] for n, a, _, _, _ in rows}; diffs = [d[t] - r for t, r in real.items()]
    off = sum(diffs) / len(diffs); mae = sum(abs(x) for x in diffs) / len(diffs)
    print(f"\ncalibration, {len(real)} teams with a real lab result (M-C pool strong minus real): " + "; ".join(f"{t.split('/')[-1][:24]} {d[t]:.1f} vs {r}" for t, r in real.items()) + f"; mean bias {off:+.1f}, MAE {mae:.1f}")
    anchor = next(a[0] for n, a, d, ill, new in rows if n == P.NP[0])
    print(f"\nanchor (Dec 11 no-prior Top 1, M-C pool strong): {anchor:.1f}; eligibility threshold {anchor - 3:.1f}")
    for n, a, d, ill, new in rows:
        if not ill and n != P.NP[0] and n not in real and n not in ("Search/Top 1", "Lead/Anti25 Top 2 Repaired", "Lead/Top 7 Glimmora") and a[0] >= anchor - 3:
            print(f"  eligible: {n[:60]}  M-C {a[0]:.1f} (predicted real about {a[0] - off:.0f} +-{mae:.0f})  M-D {d[0]:.1f}  drop {a[0] - d[0]:+.1f}")


if __name__ == "__main__":
    run() if sys.argv[1] == "run" else analyse()
