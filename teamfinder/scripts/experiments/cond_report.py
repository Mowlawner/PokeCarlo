"""Per-matchup base vs cond-mamo table from an item3.py json (unpaired two-proportion CI; Wilson per arm)."""
import json, math, sys
d = json.load(open(sys.argv[1]))
def wil(w, n, z=1.96):
    p = w / n; q = 1 + z*z/n; c = (p + z*z/2/n)/q; h = z*math.sqrt(p*(1-p)/n + z*z/4/n/n)/q
    return 100*(c-h), 100*(c+h)
rows = {}
for k, v in d.items():
    var, opp, pol, team = k.split("|")
    rows.setdefault(opp, {})[var] = v
va = []; vb = []; pa_all = []; pb_all = []
print(f"{'opponent':22} {'base':>20} {'cond-mamo':>20} {'diff (95% CI)':>22}")
for o, r in rows.items():
    a, b = r["base"], r["cond-mamo"]
    pa, pb = a["wins"]/a["games"], b["wins"]/b["games"]
    se = math.sqrt(pa*(1-pa)/a["games"] + pb*(1-pb)/b["games"])
    la, ha = wil(a["wins"], a["games"]); lb, hb = wil(b["wins"], b["games"])
    print(f"{o:22} {100*pa:5.1f} [{la:4.1f},{ha:4.1f}] {100*pb:5.1f} [{lb:4.1f},{hb:4.1f}] {100*(pb-pa):+6.1f} [{100*(pb-pa-1.96*se):+5.1f},{100*(pb-pa+1.96*se):+5.1f}]")
    pa_all.append(pa); pb_all.append(pb)
    va.append(pa*(1-pa)/a["games"]); vb.append(pb*(1-pb)/b["games"])
n = len(rows); mb, mc = 100*sum(pa_all)/n, 100*sum(pb_all)/n
se = 100*math.sqrt(sum(va)+sum(vb))/n
print(f"{n}-opponent mean: base {mb:.1f}  cond-mamo {mc:.1f}  diff {mc-mb:+.2f} [{mc-mb-1.96*se:+.2f},{mc-mb+1.96*se:+.2f}]")
