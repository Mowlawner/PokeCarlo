"""Doubles pilot, short test (pure python): proven teams with 1-2 members swapped and sets shuffled.

A variant of a proven TRAIN team: with probability p_keep nothing is swapped, otherwise 1 or 2 members (complete proven sets: species, item, ability, nature,
spread, 4 moves) are replaced by members of OTHER proven train teams. Then the order of the six members and the order of each member's four moves are
shuffled. Legality: Species Clause and Item Clause are kept by construction; pikapro's own validator has the last word (rl.teams.from_export_texts drops
anything it rejects). Donors come from the train split only: hourly and final-test teams never enter."""
from __future__ import annotations
import random, re
from typing import Sequence


def split_blocks(text: str) -> list[str]:
    return [b.strip("\n") for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]


def species(block: str) -> str:
    head = block.splitlines()[0].split(" @ ")[0].strip()
    head = re.sub(r"\s\((M|F)\)$", "", head)
    m = re.search(r"\(([^()]+)\)$", head)           # Nickname (Species)
    return (m.group(1) if m else head).strip()


def item(block: str) -> str:
    h = block.splitlines()[0]
    return h.split(" @ ")[1].strip() if " @ " in h else ""


def shuffle_moves(block: str, rng: random.Random) -> str:
    lines = block.splitlines(); mv = [l for l in lines if l.startswith("- ")]; rng.shuffle(mv)
    it = iter(mv); return "\n".join(next(it) if l.startswith("- ") else l for l in lines)


def variant(team_blocks: Sequence[str], donors: Sequence[str], rng: random.Random, p_keep: float = 0.2, max_swap: int = 2) -> tuple[str, int]:
    """One variant of a team (list of 6 member blocks). donors: member blocks of other proven train teams. Returns (text, members swapped)."""
    blocks = list(team_blocks); k = 0 if rng.random() < p_keep else rng.randint(1, max_swap)
    done = 0
    for _ in range(k):
        i = rng.randrange(len(blocks)); rest = blocks[:i] + blocks[i + 1:]
        sp = {species(b) for b in rest}; its = {item(b) for b in rest}
        for _try in range(40):
            d = rng.choice(donors)
            if species(d) not in sp and (not item(d) or item(d) not in its): blocks[i] = d; done += 1; break
    rng.shuffle(blocks)
    return "\n\n".join(shuffle_moves(b, rng) for b in blocks) + "\n", done


def make_variants(train_texts: dict[str, str], n: int, seed: int, p_keep: float = 0.2, max_swap: int = 2) -> list[tuple[str, str, int]]:
    """n variants over the train teams {id: text}, round-robin over teams so every team gets about n/len variants. Returns [(label, text, swapped)]."""
    rng = random.Random(seed); ids = sorted(train_texts); blocks = {i: split_blocks(train_texts[i]) for i in ids}
    out = []
    for j in range(n):
        tid = ids[j % len(ids)]
        # donors: members of other teams (random sample each time keeps this cheap)
        donors = [b for o in rng.sample(ids, 8) if o != tid for b in blocks[o]]
        text, k = variant(blocks[tid], donors, rng, p_keep, max_swap)
        out.append((f"{tid}~{j}", text, k))
    return out
