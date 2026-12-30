"""Doubles pilot: pure-python helpers (no pikapro import) shared by the pikapro-venv and teamfinder-venv scripts."""
import json, random
from pathlib import Path
RUN = Path(__file__).resolve().parents[2] / "data" / "runs" / "pikapro_doubles"
TEAM_DIR = RUN / "teams"


def load_pool():
    return json.loads((RUN / "pool.json").read_text(encoding="utf-8"))


def split_ids(split):
    return sorted(t["id"] for t in load_pool() if t["split"] == split)


def make_pairs(split, n, seed):
    """n random pairs (a, b) of two DIFFERENT teams of one split, reproducible from the seed."""
    ids = split_ids(split); rng = random.Random(seed)
    return [tuple(rng.sample(ids, 2)) for _ in range(n)]


# fixed pair sets (seeds committed in the protocol)
PAIR_SETS = {"hourly": ("hourly", 100, 9201), "final": ("final", 200, 9202), "train": ("train", 200, 9203)}


def pair_set(name):
    if name == "validation":        # stage (b) validation teams (every 20th sorted train id; same as stage_b_rollout.val_pairs): never the final-test split
        ids = sorted(split_ids("train"))[::20]; rng = random.Random(9301); return [tuple(rng.sample(ids, 2)) for _ in range(100)]
    split, n, seed = PAIR_SETS[name]
    return make_pairs(split, n, seed)


def pair_stats(per_pair, seed=9001, n=10000):
    """per_pair: list of win rates (one per team pair). Mean and percentile CI, resampling PAIRS."""
    import numpy as np
    x = np.asarray(per_pair, float); rng = np.random.default_rng(seed)
    m = x[rng.integers(0, len(x), (n, len(x)))].mean(1)
    return float(x.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))
