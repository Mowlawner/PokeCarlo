"""Bridges to the local Pokémon Showdown checkout: data/validator (via node) and the server."""

from __future__ import annotations

import atexit
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

from . import localconfig

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
SHOWDOWN_DIR = Path(os.environ.get("SHOWDOWN_DIR") or localconfig.path("showdown", "dir"))
BRIDGE_JS = PACKAGE_ROOT / "tools" / "bridge.js"
CACHE_DIR = Path(os.environ.get("TEAMFINDER_CACHE") or localconfig.path("paths", "cache_dir"))


class ShowdownError(RuntimeError):
    pass


class Bridge:
    """A persistent `node tools/bridge.js` process speaking JSON lines."""

    def __init__(self, showdown_dir: Path = SHOWDOWN_DIR):
        if not (showdown_dir / "dist" / "sim").exists():
            raise ShowdownError(f"No built Showdown at {showdown_dir} (run `node build` there)")
        self._proc = subprocess.Popen(
            ["node", str(BRIDGE_JS), str(showdown_dir)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", bufsize=1,
        )
        self._lock = threading.Lock()
        self._next_id = 0
        atexit.register(self.close)

    def call(self, cmd: str, **kwargs):
        with self._lock:
            self._next_id += 1
            assert self._proc.stdin and self._proc.stdout
            self._proc.stdin.write(json.dumps({"id": self._next_id, "cmd": cmd, **kwargs}) + "\n")
            self._proc.stdin.flush()
            line = self._proc.stdout.readline()
        if not line:
            raise ShowdownError("bridge process exited")
        resp = json.loads(line)
        if not resp["ok"]:
            raise ShowdownError(resp["error"])
        return resp["result"]

    def close(self) -> None:
        if self._proc.poll() is None:
            self._proc.stdin.close()  # type: ignore[union-attr]
            self._proc.wait(timeout=5)
        if self._proc.stdout and not self._proc.stdout.closed:
            self._proc.stdout.close()


_bridge: Bridge | None = None


def bridge() -> Bridge:
    global _bridge
    if _bridge is None:
        _bridge = Bridge()
    return _bridge


def showdown_revision() -> str:
    return bridge().call("version")[:10]


def validate_teams(format_id: str, team_texts: list[str]) -> list[list[str]]:
    """Validate Showdown-export team texts; returns one problem list per team ([] = legal)."""
    if not team_texts:
        return []
    return bridge().call("validate", format=format_id, teams=team_texts)


# --- server -----------------------------------------------------------------

def server_running(port: int = 8000, host: str = "localhost") -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def ensure_server(port: int = 8000, timeout: float = 60.0) -> subprocess.Popen | None:
    """Start a local `--no-security` Showdown server unless one is already listening.

    Returns the process if we started it (caller may terminate it), else None.
    """
    if server_running(port):
        return None
    log = open(CACHE_DIR / "showdown-server.log", "a") if CACHE_DIR.exists() else subprocess.DEVNULL
    proc = subprocess.Popen(
        ["node", "pokemon-showdown", "start", "--no-security", str(port)],
        cwd=SHOWDOWN_DIR, stdout=log, stderr=subprocess.STDOUT,
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if server_running(port):
            return proc
        if proc.poll() is not None:
            raise ShowdownError(f"Showdown server exited with code {proc.returncode}")
        time.sleep(0.25)
    proc.terminate()
    raise ShowdownError("Showdown server did not start in time")
