"""Writes the Smogon usage priors the `richer` observation reads (teamfinder venv, run from teamfinder/):  python scripts/pikapro/export_usage.py OUT.txt
One line per species: name TAB move:p;move:p;... (top 14) TAB item:p;... (top 8) TAB ability:p;... . p = marginal probability among that species' sets (Smogon `chaos`, the
Reg M-C ladder stats that the project uses for Reg M-D: see AGENTS.md). Names are Smogon's; Mega formes are folded into the base species by the reader."""
import sys
from pathlib import Path
from teamfinder import formats, stats

spec = formats.get_format("doubles-md")
st = stats.UsageStats.load(spec.stats)
lines = []
for sp in st.ranked():
    f = lambda t, k: ";".join(f"{n}:{p:.3f}" for n, p in list(t.items())[:k])
    lines.append("\t".join([sp.name, f(sp.moves, 14), f(sp.items, 8), f(sp.abilities, 3)]))
Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True); Path(sys.argv[1]).write_text("\n".join(lines) + "\n", encoding="utf-8")
print(len(lines), "species;", st.provenance.get("month"), st.provenance.get("cutoff"))
