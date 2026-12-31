"""Summary of dbl_probe_b.py output (pikapro venv).  dbl_probe_report.py SWITCH.jsonl [PROTECT.jsonl] OUT.json"""
import json, sys
from pathlib import Path
import numpy as np
rng = np.random.default_rng(9001)
def ci(x, n=10000):
    x = np.asarray(x, float); b = x[rng.integers(0, len(x), (n, len(x)))].mean(1); return [float(x.mean()), float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))]
out = {}
for f in sys.argv[1:-1]:
    recs = [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]; ok = [r for r in recs if "cfg" in r]; kind = ok[0]["kind"]; o = dict(kind=kind, positions=len(ok), skipped=len(recs) - len(ok))
    o["turn_mean"] = float(np.mean([r["turn"] for r in ok])); o["p_net_mean"] = float(np.mean([r["p_net"] for r in ok])); o["p_voluntary_switch_mass_mean"] = float(np.mean([r["p_switch"] for r in ok])); o["p_switch_mass_median"] = float(np.median([r["p_switch"] for r in ok]))
    o["n_alternatives_mean"] = float(np.mean([len(r["alts"]) for r in ok])); o["cfg"] = {}
    for c in ok[0]["cfg"]:
        g = []; null = []; s1 = []; v_gain = []; vb_net = []; vb_alt = []; share_pos = []
        for r in ok:
            x = r["cfg"][c]; cf = x["confirm"]; g.append(cf["best"]["score"] - cf["net"]["score"]); null.append(cf["net2"]["score"] - cf["net"]["score"])
            st = x["stage1"]; s1.append(max(v["score"] for k, v in st.items() if k != "net") - st["net"]["score"])
            if c in ("W", "Wh") and cf["best"].get("v1") is not None and cf["net"].get("v1") is not None:
                v_gain.append((cf["best"]["v1"] - cf["net"]["v1"]) / 2); vb_net.append(cf["net"]["v1"] - (2 * cf["net"]["score"] - 1)); vb_alt.append(cf["best"]["v1"] - (2 * cf["best"]["score"] - 1))
        d = dict(gain_best_minus_net_confirmed=ci(g), null_control=ci(null), stage1_gain_of_max_selection_biased=ci(s1), share_positions_gain_positive=float(np.mean(np.array(g) > 0)), share_negative=float(np.mean(np.array(g) < 0)))
        if v_gain: d.update(value_implied_gain_best_minus_net=ci(v_gain), value_bias_net_choice_v1_minus_outcome=ci(vb_net), value_bias_best_alternative=ci(vb_alt))
        o["cfg"][c] = d
    out[kind] = o
Path(sys.argv[-1]).write_text(json.dumps(out, indent=1))
for k, o in out.items():
    print(k, {a: (round(b, 4) if isinstance(b, float) else b) for a, b in o.items() if a != "cfg"})
    for c, d in o["cfg"].items(): print("  ", c, {a: ([round(100 * z, 1) for z in b] if isinstance(b, list) else round(b, 3)) for a, b in d.items()})
