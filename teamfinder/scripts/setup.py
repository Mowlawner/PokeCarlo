"""One-command setup of the Showdown server and the spectator client (idempotent; safe to rerun).

    python scripts/setup.py [--no-client] [--no-install]

1. clones the pinned Pokemon Showdown revision into vendor/pokemon-showdown, `npm install` + `node build`;
2. writes its config/config.js from the example with the worker counts from local.toml and `forcewin` on the default
   group (bots use /editbattle reseed for common random numbers);
3. clones the pokemon-showdown-client at its pinned revision into vendor/pokemon-showdown-client and builds it;
4. creates teamfinder/local.toml from local.example.toml if missing.
Checkouts live under vendor/ (gitignored). Paths and ports come from teamfinder/local.toml.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from teamfinder import localconfig  # noqa: E402

SERVER_REPO, SERVER_REV = "https://github.com/smogon/pokemon-showdown.git", "59d1ddf8aa3d01bb54ad3a5a0721b8543f5ceeb4"
CLIENT_REPO, CLIENT_REV = "https://github.com/smogon/pokemon-showdown-client.git", "ce010f8d7c2a526368797e381a5be6b12f23a17b"
NPM = "npm.cmd" if sys.platform == "win32" else "npm"
FORCEWIN_NOTE = "   // teamfinder: lets bots reseed the battle PRNG (/editbattle reseed)"


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print("  $", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def check_tools(client: bool) -> None:
    for tool in ("git", "node", NPM):
        if shutil.which(tool) is None:
            sys.exit(f"missing required tool: {tool}")
    out = subprocess.run(["node", "--version"], capture_output=True, text=True).stdout.strip()
    major = int(out.lstrip("v").split(".")[0])
    need = 24 if client else 20
    if major < need:
        sys.exit(f"node {out} is too old (need >= {need}{' for the client build' if client else ''})")
    if sys.version_info < (3, 11):
        sys.exit("python >= 3.11 needed (3.13 recommended)")
    print(f"node {out}, python {sys.version.split()[0]}")


def checkout(dest: Path, repo: str, rev: str) -> None:
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--filter=blob:none", repo, str(dest)])
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=dest, capture_output=True, text=True).stdout.strip()
    if head != rev:
        run(["git", "fetch", "origin", rev], cwd=dest) if subprocess.run(
            ["git", "cat-file", "-e", rev], cwd=dest, capture_output=True).returncode else None
        run(["git", "checkout", "--detach", rev], cwd=dest)


def write_server_config(sd: Path) -> None:
    cfg = sd / "config" / "config.js"
    if not cfg.exists():
        shutil.copy(sd / "config" / "config-example.js", cfg)
    s = cfg.read_text(encoding="utf-8")
    s = re.sub(r"(\bsimulator:\s*)\d+", rf"\g<1>{localconfig.get('showdown', 'simulators')}", s, count=1)
    s = re.sub(r"(\bvalidator:\s*)\d+", rf"\g<1>{localconfig.get('showdown', 'validators')}", s, count=1)
    s = re.sub(r"(exports\.port\s*=\s*)\d+", rf"\g<1>{localconfig.get('showdown', 'port')}", s, count=1)
    if FORCEWIN_NOTE.strip() not in s:
        new = re.sub(r"(\{\s*symbol: ' ',\s*ipself: true,)", rf"\1\n\t\tforcewin: true,{FORCEWIN_NOTE}", s, count=1)
        if new == s:
            sys.exit("could not add forcewin to the default group in config.js; add `forcewin: true` to the "
                     "`symbol: ' '` entry of exports.grouplist by hand")
        s = new
    cfg.write_text(s, encoding="utf-8")
    print(f"wrote {cfg}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-client", action="store_true", help="skip the spectator client")
    ap.add_argument("--no-install", action="store_true", help="skip npm install / build (checkout and config only)")
    a = ap.parse_args()
    check_tools(client=not a.no_client)
    local = ROOT / "local.toml"
    if not local.exists():
        shutil.copy(ROOT / "local.example.toml", local)
        print(f"created {local} from local.example.toml")
    sd = localconfig.path("showdown", "dir")
    print(f"== Showdown server -> {sd} @ {SERVER_REV[:9]}")
    checkout(sd, SERVER_REPO, SERVER_REV)
    if not a.no_install:
        run([NPM, "install", "--no-audit", "--no-fund"], cwd=sd)
        run(["node", "build"], cwd=sd)
    write_server_config(sd)
    if not a.no_client:
        cd = localconfig.path("spectator", "client_dir")
        print(f"== Showdown client -> {cd} @ {CLIENT_REV[:9]}")
        checkout(cd, CLIENT_REPO, CLIENT_REV)
        if not a.no_install:
            run([NPM, "install", "--no-audit", "--no-fund"], cwd=cd)
            run(["node", "build"], cwd=cd)
    print("\nsetup done. Next: python -m pytest -q   (starts the server on demand)"
          "\n             python -m teamfinder spectate   (watch battles from other machines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
