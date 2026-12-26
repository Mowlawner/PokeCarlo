import json, random, sys
from dataclasses import replace
from teamfinder.formats import get_format
from teamfinder.battle import policy_context
from teamfinder.stats import load_usage, load_rank_stats
from teamfinder.pool import CandidatePool
from teamfinder.generator import TeamSampler
from teamfinder.constraints import Constraints
from teamfinder.teams import TeamFile, Team
from teamfinder import setsanity
from teamfinder.dex import to_id

F = "C:/Users/elias/PycharmProjects/PokeCarlo-tech/teamfinder/my_teams.txt"
tf = TeamFile.load(F)
FOLDERS = ("Search Mono Grass", "Search No Species Prior", "Search Usage Prior", "Search Singles")
SKIP = ("Search Clean",)
out, report = [], []
samplers = {}
def sampler(fmt):
    if fmt not in samplers:
        key = "singles-md" if "bss" in fmt else "doubles-md"
        spec = get_format(key); ctx = policy_context(spec)
        pool = CandidatePool.build(load_usage(spec), ctx.dex, Constraints(), include_unused=True, rb_sets=True)
        samplers[fmt] = (TeamSampler(pool, sane_sets=True), ctx.dex)
    return samplers[fmt]
SAFE = ["Sitrus Berry", "Leftovers", "Focus Sash", "Lum Berry", "Safety Goggles", "Shuca Berry"]
for t in tf.teams:
    if not (t.folder or "").startswith(FOLDERS) or "Off-meta" not in t.name: continue
    smp, dex = sampler(t.format)
    before = setsanity.check_team(t, dex)
    if not [b for b in before if b[0] in ("junk-move", "off-role-move", "item-cannot-trigger", "item-mismatch", "bad-move")]:
        continue
    rng = random.Random(1)
    sets = smp._sanitize(list(t.sets), range(len(t.sets)), rng)
    # fallback for items the usage pool could not replace
    for i in range(len(sets)):
        for _ in range(3):
            nt = Team(tuple(sets), name=t.name, format=t.format)
            bad = [x for x in setsanity.check_team(nt, dex) if x[0] in ("item-cannot-trigger", "item-mismatch") and sets[i].species in x[1]]
            if not bad: break
            used = {to_id(s.item) for s in sets}
            cand = next((c for c in SAFE if to_id(c) not in used), None)
            if cand is None: break
            sets[i] = replace(sets[i], item=cand)
    nt = Team(tuple(sets), name=t.name, format=t.format, folder=t.folder)
    changed = [(a, b) for a, b in zip(t.sets, nt.sets) if a != b]
    if not changed: continue
    after = setsanity.check_team(nt, dex)
    report.append({"team": t.label if hasattr(t, "label") else f"{t.folder}/{t.name}", "changes": [
        {"species": a.species, "item": [a.item, b.item], "moves": [list(a.moves), list(b.moves)], "evs": [list(a.evs), list(b.evs)], "nature": [a.nature, b.nature]}
        for a, b in changed], "problems_before": [x[1] for x in before], "problems_after": [x[1] for x in after]})
    folder = "Search Clean Singles" if "bss" in t.format else "Search Clean"
    out.append(Team(tuple(sets), name=f"{(t.folder or '').replace('Search ','')}/{t.name} clean", format=t.format, folder=folder))
tf.append(out)
json.dump(report, open("clean-report.json", "w"), indent=1)
print(len(out), "teams changed")
for r in report:
    print(r["team"], "| left:", len(r["problems_after"]))
