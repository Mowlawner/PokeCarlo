"""Play the doubles net yourself on a local Showdown server, with any team, and keep the replays. (pikapro venv; run from the repo root)

  vendor\\pikapro\\venv\\Scripts\\python.exe -I -u teamfinder\\scripts\\pikapro\\dbl_play.py --checkpoint vendor\\pikapro\\work\\doubles\\final_ema.pt --team Fixtures_Sand.txt

--team   the NET's team: a team file (Showdown export text) or the id of a proven team from the pool (data/runs/pikapro_doubles/teams/<id>.txt)
--games  how many challenges to accept before stopping (default 5); --user the net's Showdown name (default PikaNet)
The script starts the local Showdown server if none listens on :8000 (and stops it again when it exits). Then open
  https://play.pokemonshowdown.com/~~localhost:8000
pick any name, build or paste YOUR team for [Gen 9 Champions] VGC 2026 Reg M-D, and challenge PikaNet in that format. The net plays greedily.
Each finished battle is saved to data/runs/pikapro_doubles/replays/ as <room>.log (the protocol lines) and <room>.html (a replay page that needs internet for
Showdown's replay viewer)."""
import argparse, asyncio, atexit, socket, subprocess, sys, time
from pathlib import Path
import numpy as np, torch

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_net                                                                  # noqa: E402
from pikapro.showdown import SessionHandler, ShowdownClient                      # noqa: E402

FORMAT = "gen9championsvgc2026regmd"; OBS, ACTIONS = 1688, 2569
REPLAYS = REPO / "teamfinder/data/runs/pikapro_doubles/replays"
HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8" /><title>{title}</title></head><body>
<div class="wrapper replay-wrapper" style="max-width:1180px;margin:0 auto">
<div class="battle"></div><div class="battle-log"></div><div class="replay-controls"></div><div class="replay-controls-2"></div>
<script type="text/plain" class="battle-log-data">{log}</script>
</div>
<script src="https://play.pokemonshowdown.com/js/replay-embed.js"></script>
</body></html>
"""


def up():
    with socket.socket() as s:
        s.settimeout(0.5); return s.connect_ex(("127.0.0.1", 8000)) == 0


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", required=True); ap.add_argument("--team", required=True); ap.add_argument("--user", default="PikaNet")
    ap.add_argument("--games", type=int, default=5)
    a = ap.parse_args()
    tp = Path(a.team)
    if not tp.exists(): tp = REPO / "teamfinder/data/runs/pikapro_doubles/teams" / (a.team if a.team.endswith(".txt") else a.team + ".txt")
    team = tp.read_text(encoding="utf-8")
    ck = torch.load(a.checkpoint, map_location="cpu", weights_only=False); hidden = (ck.get("args") or {}).get("hidden", 512)
    first = next(v for k, v in ck["model"].items() if v.ndim == 2); obs_size = int(first.shape[-1])
    obs_kind = "basic" if obs_size == OBS else (ck.get("args") or {}).get("obs", "rich")
    net = agent_net.load(a.checkpoint, obs_size, ACTIONS, hidden); torch.set_num_threads(2)

    def policy(obs, mask):
        with torch.no_grad():
            m = torch.as_tensor(np.asarray(mask)).bool()[None]
            dist, _ = net(torch.as_tensor(np.asarray(obs), dtype=torch.float32)[None], m | ~m.any(-1, keepdim=True)); return int(dist.probs.argmax(-1))

    server = None
    if not up():
        server = subprocess.Popen(["node", "pokemon-showdown", "start", "--no-security", "8000"], cwd=REPO / "vendor/pokemon-showdown", stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        atexit.register(lambda: server.poll() is None and subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True))
        for _ in range(240):
            if up(): break
            time.sleep(0.25)
        print("started a local Showdown server on :8000 (stopped when this script exits)")
    REPLAYS.mkdir(parents=True, exist_ok=True)
    handler = SessionHandler(policy, observation=obs_kind, masks="joint")
    print(f"PikaNet ({a.user}) plays {tp.name} with {Path(a.checkpoint).name}. Open https://play.pokemonshowdown.com/~~localhost:8000 , challenge {a.user} in [Gen 9 Champions] VGC 2026 Reg M-D.", flush=True)
    async with ShowdownClient(a.user, server="local", handler=handler, max_concurrent=1, log_dir=str(REPLAYS)) as client:
        results = await client.accept_challenges(n=a.games, team=team, format=FORMAT)
    for r in results:
        lf = REPLAYS / f"{r.room}.log"
        if lf.exists():
            lines = [l for l in lf.read_text(encoding="utf-8").splitlines() if not l.startswith("|request|")]
            (REPLAYS / f"{r.room}.html").write_text(HTML.format(title=r.room, log="\n".join(lines).replace("</script>", "<\\/script>")), encoding="utf-8")
        print(f"{r.room}: {'the net won' if r.won else 'you won' if r.won is False else 'tie/unfinished'} in {r.turns} turns -> {REPLAYS / (r.room + '.html')}")


if __name__ == "__main__":
    try: asyncio.run(main())
    except KeyboardInterrupt: pass
