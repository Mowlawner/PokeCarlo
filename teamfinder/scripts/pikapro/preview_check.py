"""Has final.pt's Takeout team-preview choice collapsed to one bring? (pikapro venv; run from the repo root)
Takeout (player 0) vs every pool team the pilot trains against (300 train + our other four) as opponents: first step = team preview.
Reports the greedy choice per opponent, how many distinct greedy choices, the modal share, and the mean entropy of the preview distribution.
Pool teams only: no held-out team is touched."""
import json, sys
from collections import Counter
from pathlib import Path
import numpy as np, torch
import pikapro.rl as rl
sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_net import Agent
T = Path("teamfinder/data/runs/pikapro_bridge/teams"); F = "championsbss"
ck = sys.argv[1] if len(sys.argv) > 1 else "vendor/pikapro/work/real/final.pt"
pool_json = json.loads((T / "pool_train.json").read_text(encoding="utf-8"))
opp_texts = [t["team"] for t in pool_json] + [(T / f"{n}.txt").read_text(encoding="utf-8") for n in ("I1T5", "I2T3", "I1T1", "TheLastInLine")]
opp = rl.teams.from_export_texts(opp_texts, F); me = rl.teams.from_export_texts([(T / "Takeout.txt").read_text(encoding="utf-8")], F)
assert len(opp) == len(opp_texts) and len(me) == 1
n = len(opp_texts)
env = rl.VecEnv(F, n=n, threads=10, seed=1, teams=(me, opp), opponent="simple_heuristics", observation="basic", masks="joint", reward="ko", max_turns=100)
step = env.reset(seed=1)
net = Agent(env.obs_shape[-1], env.mask_width, 256); net.load_state_dict(torch.load(ck, map_location="cpu", weights_only=False)["model"]); net.eval()
mask = torch.as_tensor(step.masks[:, 0]); obs = torch.as_tensor(step.obs[:, 0])
with torch.no_grad(): dist, _ = net(obs, mask)
probs = dist.probs.numpy(); greedy = probs.argmax(-1); ent = dist.entropy().numpy()
kinds = Counter(env.space.describe(int(a)).split()[0] for a in greedy)
sp = env.space
print("preview legal actions per env:", int(mask.sum(-1).float().mean()), "| first-action kinds:", dict(kinds))
cnt = Counter(int(a) for a in greedy)
print(f"{n} opponents: {len(cnt)} distinct greedy preview choices; modal choice share {max(cnt.values()) / n:.3f}; mean entropy {ent.mean():.3f} nats (max {np.log(mask.sum(-1).float().mean().item()):.2f})")
desc = lambda a: sp.describe(int(a))
print("greedy preview choices (describe: share of opponents):", [(desc(a), round(c / n, 3)) for a, c in cnt.most_common(10)])
mass = Counter()
for a, pr in zip(range(probs.shape[1]), probs.mean(0)): mass[a] = pr
top = sorted(mass.items(), key=lambda kv: -kv[1])[:5]
print("mean probability of the five most likely preview choices:", [(sp.describe(a), round(float(p), 3)) for a, p in top])
print("mean probability of the greedy choice per env:", float(probs.max(-1).mean()))
