"""Machine-local settings: `teamfinder/local.toml` (gitignored; copy `local.example.toml`), then environment, then defaults.

Everything that differs between machines lives there: the Showdown checkout, the server port and host, the client
checkout and port, worker counts, cache and output directories. Relative paths are relative to the repository root.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PACKAGE_ROOT.parent
LOCAL_TOML = Path(os.environ.get("TEAMFINDER_LOCAL", PACKAGE_ROOT / "local.toml"))

DEFAULTS: dict[str, dict] = {
    "showdown": {"dir": "vendor/pokemon-showdown", "port": 8000, "host": "localhost", "simulators": 8, "validators": 4},
    "spectator": {"client_dir": "vendor/pokemon-showdown-client", "client_port": 8080, "server_host": "auto"},
    "paths": {"cache_dir": "teamfinder/data/cache", "runs_dir": "teamfinder/data/runs",
              "md_opponents_dir": "teamfinder/md_opponents"},
    "run": {"workers": 8},
}


def _load() -> dict[str, dict]:
    data: dict = {}
    if LOCAL_TOML.exists():
        data = tomllib.loads(LOCAL_TOML.read_text(encoding="utf-8"))
    return {sec: {**vals, **data.get(sec, {})} for sec, vals in DEFAULTS.items()}


def get(section: str, key: str):
    return _load()[section][key]


def path(section: str, key: str) -> Path:
    p = Path(str(get(section, key))).expanduser()
    return p if p.is_absolute() else REPO_ROOT / p


def lan_ip() -> str:
    """This machine's LAN address (the interface a default route would use); 127.0.0.1 if there is none."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))     # no packet is sent for a UDP connect
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def server_host() -> str:
    """The host browsers on other machines should use for the Showdown server ('auto' = this machine's LAN IP)."""
    h = str(get("spectator", "server_host"))
    return lan_ip() if h == "auto" else h
