import random

from teamfinder.synergy import TeamResult, pair_synergy


def _teams(rng, n=4000):
    """Six of 12 species per team; A+B together win 75%, any other team 50%, so only A+B has synergy."""
    sp = [chr(65 + i) for i in range(12)]
    out = []
    for _ in range(n):
        team = frozenset(rng.sample(sp, 6))
        p = 0.75 if {"A", "B"} <= team else 0.5
        g = 20
        out.append(TeamResult(team, sum(rng.random() < p for _ in range(g)), g, "t"))
    return out


def test_planted_pair_found_and_others_null():
    stats, meta = pair_synergy(_teams(random.Random(3)), min_teams=30)
    by = {(p.a, p.b): p for p in stats}
    ab = by[("A", "B")]
    assert ab.lift > 0.04 and ab.ci[0] > 0       # conservative: the members' effects absorb part of the interaction
    assert ab.lift == max(p.lift for p in stats)
    unrelated = [p for k, p in by.items() if not {"A", "B"} & set(k)]
    covered = sum(p.ci[0] <= 0 <= p.ci[1] for p in unrelated) / len(unrelated)
    assert covered > 0.85                         # nominal 95%
    assert meta["teams"] == 4000


def test_inseparable_pair_has_no_lift():
    rows = [TeamResult(frozenset("ABCDEF"), 10, 20, "t") for _ in range(40)] + \
           [TeamResult(frozenset("AGHIJK"), 10, 20, "t") for _ in range(40)]
    stats, _ = pair_synergy(rows, min_teams=30, min_apart=10)
    bc = next(p for p in stats if (p.a, p.b) == ("B", "C"))
    assert bc.lift is None and bc.teams == 40
