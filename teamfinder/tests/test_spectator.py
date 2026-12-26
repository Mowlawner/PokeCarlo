"""Local config, the setup script's config edit, and the static client server."""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

from teamfinder import localconfig

ROOT = Path(__file__).resolve().parent.parent


def test_defaults_and_local_toml_override(tmp_path, monkeypatch):
    local = tmp_path / "local.toml"
    local.write_text('[spectator]\nclient_port = 9090\nserver_host = "10.0.0.5"\n[run]\nworkers = 3\n', encoding="utf-8")
    monkeypatch.setattr(localconfig, "LOCAL_TOML", local)
    assert localconfig.get("spectator", "client_port") == 9090
    assert localconfig.server_host() == "10.0.0.5"
    assert localconfig.get("run", "workers") == 3
    assert localconfig.get("showdown", "port") == 8000                 # untouched keys keep their defaults
    monkeypatch.setattr(localconfig, "LOCAL_TOML", tmp_path / "missing.toml")
    assert localconfig.get("spectator", "client_port") == 8080
    assert localconfig.path("showdown", "dir") == localconfig.REPO_ROOT / "vendor" / "pokemon-showdown"


def test_lan_ip_is_an_address():
    socket.inet_aton(localconfig.lan_ip())


def test_setup_edits_server_config_idempotently(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import setup
    example = localconfig.path("showdown", "dir") / "config" / "config-example.js"
    if not example.exists():
        pytest.skip("no Showdown checkout")
    (tmp_path / "config").mkdir()
    shutil.copy(example, tmp_path / "config" / "config-example.js")
    setup.write_server_config(tmp_path)
    setup.write_server_config(tmp_path)
    s = (tmp_path / "config" / "config.js").read_text(encoding="utf-8")
    assert s.count("forcewin: true,   // teamfinder") == 1


def test_static_server_injects_the_randomuuid_polyfill(tmp_path):
    if shutil.which("node") is None:
        pytest.skip("no node")
    site = tmp_path / "client" / "play.pokemonshowdown.com"
    site.mkdir(parents=True)
    (site / "testclient-new.html").write_text("<html><head><title>x</title></head><body>hi</body></html>", encoding="utf-8")
    (site / "a.js").write_text("1", encoding="utf-8")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen(["node", str(ROOT / "tools" / "serve_client.js"), str(tmp_path / "client"), str(port), "127.0.0.1"],
                            stdout=subprocess.PIPE, text=True)
    try:
        proc.stdout.readline()
        html = urllib.request.urlopen(f"http://127.0.0.1:{port}/testclient-new.html", timeout=5).read().decode()
        assert "crypto.randomUUID" in html and html.index("randomUUID") < html.index("<title>")
        assert urllib.request.urlopen(f"http://127.0.0.1:{port}/a.js", timeout=5).read() == b"1"
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/../x", timeout=5)
        assert e.value.code in (403, 404)
    finally:
        proc.terminate()
