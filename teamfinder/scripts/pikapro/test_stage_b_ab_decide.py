"""Unit test of the decision step of stage_b_ab.py (pikapro venv): none / one / both pass, crash, tie. Run: vendor\\pikapro\\venv\\Scripts\\python.exe teamfinder\\scripts\\pikapro\\test_stage_b_ab_decide.py"""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage_b_ab import decide, arm_passes
mk = lambda lo, val, st="done": {"status": st, "hourly_vs_net2_ci": [lo, lo + 0.03], "val_mean": val}
cases = [("none pass", {"A": mk(-0.01, .26), "B": mk(-0.02, .27)}, None, []), ("only A", {"A": mk(0.004, .26), "B": mk(-0.02, .27)}, "A", ["A"]), ("only B", {"A": mk(-0.004, .26), "B": mk(0.001, .25)}, "B", ["B"]),
         ("both, B higher validation", {"A": mk(0.004, .26), "B": mk(0.002, .27)}, "B", ["A", "B"]), ("both, A higher validation", {"A": mk(0.004, .28), "B": mk(0.002, .27)}, "A", ["A", "B"]), ("both, tie", {"A": mk(0.004, .27), "B": mk(0.002, .27)}, "A", ["A", "B"]),
         ("A crashed, B passes", {"A": {"status": "crashed"}, "B": mk(0.002, .27)}, "B", ["B"]), ("A crashed, B fails", {"A": {"status": "crashed"}, "B": mk(-0.002, .27)}, None, []), ("both crashed", {"A": {"status": "crashed"}, "B": {"status": "crashed"}}, None, []),
         ("lower end exactly 0 does not pass", {"A": mk(0.0, .3), "B": mk(-0.01, .2)}, None, [])]
bad = 0
for name, r, w, p in cases:
    got = decide(r); ok = got == (w, p); bad += not ok; print("OK  " if ok else "FAIL", name, got)
print("forced:", decide({}, "A"), decide({"A": mk(.01, .3), "B": mk(.01, .2)}, "none"), decide({"A": mk(0, .3), "B": mk(0, .2)}, "AB"))
sys.exit(1 if bad else 0)
