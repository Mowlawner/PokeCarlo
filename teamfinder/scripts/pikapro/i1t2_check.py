import sys, torch, numpy as np, pikapro.rl as rl
sys.path.insert(0, "teamfinder/scripts/pikapro")
from agent_net import load
T = "teamfinder/data/runs/pikapro_bridge/teams/"
net = load("vendor/pikapro/work/real/final.pt")
def pol(s, e):
    m = torch.as_tensor(s.masks[:, 0]); asked = m.any(-1)
    with torch.no_grad(): d, _ = net(torch.as_tensor(s.obs[:, 0]), m | ~asked[:, None])
    return np.where(asked.numpy(), d.probs.argmax(-1).numpy(), -1)
for nm in ("I1T2", "Takeout", "I2T3"):
    txt = open(T + nm + ".txt", encoding="utf-8").read()
    r = rl.eval.evaluate(pol, "simple_heuristics", "championsbss", 300, seed=5, teams=[(txt, txt)], observation="basic", masks="joint", max_turns=100, threads=8)
    print(nm, "net vs simple_heuristics (pikapro engine, mirror):", r.wins, r.losses, r.ties, f"{100*r.win_rate:.1f}%")
txt = open(T + "I1T2.txt", encoding="utf-8").read()
env = rl.VecEnv("championsbss", n=1, threads=1, seed=1, teams=[(txt, txt)], opponent="simple_heuristics", observation="basic", masks="joint", reward="ko", max_turns=100, record=True)
st = env.reset(seed=1)
while True:
    st = env.step(np.asarray(pol(st, env))[:, None] if False else np.stack([pol(st, env), np.full(1, -1)], 1))
    if st.terminated[0] or st.truncated[0]: break
print("net's recorded choices on I1T2 in the training engine:", [(s, str(c)) for s, c in env.record(0)["choices"][:3]])
