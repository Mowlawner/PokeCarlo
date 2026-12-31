"""Step 2 (follow-up): how often Emergency Exit, Cursed Body, Aura Guard and Stance Change actually come up in the games
played, from the battle logs of every Foul Play run.

  ability_counts.py RUN.jsonl [RUN.jsonl ...]

- Emergency Exit: `-activate|...|ability: Emergency Exit` (Showdown then switches the holder out mid-turn).
- Cursed Body: `-start|...|Disable|...|[from] ability: Cursed Body`.
- Stance Change: `-formechange|...|Aegislash-Blade` or back to `Aegislash` (no [from] tag in the log).
- Aura Guard (Lucario-Mega-Z: contact damage taken x0.5) leaves no log line, so this counts damaging contact moves that hit
  a Mega Evolved Lucario-Z (`move` into it followed by `-damage` on it).
Per ability: activations, games with at least one, and games where the holder was on the field.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).parent))
from mega_audit import load                                          # noqa: E402
from teamfinder.dex import Dex, to_id                                  # noqa: E402


def main(runs):
    dex = Dex.load("gen9championsbssregmd")
    contact = {k for k, m in dex.moves.items() if (m.get("flags") or {}).get("contact")}
    act = Counter(); games_with = Counter(); games_holder = Counter(); total = 0
    for run in runs:
        rows, logs = load(Path(run))
        for job, log in logs.items():
            total += 1
            seen = set(); on_field = set(); luca_z = set()        # idents of Mega Lucario-Z
            for i, m in enumerate(log):
                p = m.split("|")
                if p[0] in ("switch", "drag"):
                    sp = p[2].split(",")[0]
                    if sp.startswith("Golisopod"):
                        on_field.add("Emergency Exit")
                    if sp.startswith("Aegislash"):
                        on_field.add("Stance Change")
                if p[0] == "-activate" and "ability: Emergency Exit" in m:
                    act["Emergency Exit"] += 1; seen.add("Emergency Exit")
                if p[0] == "-start" and "Disable" in m and "Cursed Body" in m:
                    act["Cursed Body"] += 1; seen.add("Cursed Body")
                if p[0] in ("-formechange", "detailschange") and len(p) > 2 and p[2].split(",")[0] in ("Aegislash-Blade", "Aegislash"):
                    act["Stance Change"] += 1; seen.add("Stance Change")
                if p[0] == "-mega" and "Lucarionite Z" in m:
                    luca_z.add(p[1][:2] + ":" + p[1].split(": ", 1)[1]); on_field.add("Aura Guard")
                if p[0] == "move" and len(p) > 3 and p[3]:
                    tgt = p[3][:2] + ":" + p[3].split(": ", 1)[-1]
                    if tgt in luca_z and to_id(p[2]) in contact:
                        nxt = log[i + 1:i + 4]
                        if any(x.startswith("-damage|" + p[3]) for x in nxt):
                            act["Aura Guard"] += 1; seen.add("Aura Guard")
            # Cursed Body holders: count games where any Cursed Body mon was sent (ability shows only on activation)
            for a in seen:
                games_with[a] += 1
            for a in on_field:
                games_holder[a] += 1
    print(f"{total} games")
    print("| ability | activations | games with one | games with the holder on the field |")
    print("|---|---|---|---|")
    for a in ("Emergency Exit", "Cursed Body", "Aura Guard", "Stance Change"):
        print(f"| {a} | {act[a]} | {games_with[a]} | {games_holder[a] if a != 'Cursed Body' else 'n/a (not visible)'} |")


if __name__ == "__main__":
    main(sys.argv[1:])
