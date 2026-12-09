import json
from pathlib import Path

import pytest

from teamfinder import showdown
from teamfinder.formats import StatsSource
from teamfinder.stats import UsageStats
from teamfinder.teams import TeamFile

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).parent / "data"

needs_showdown = pytest.mark.skipif(not (showdown.SHOWDOWN_DIR / "dist" / "sim").exists(),
                                    reason="built Showdown checkout not found")
needs_server = pytest.mark.skipif(not showdown.server_running(), reason="no Showdown server on :8000")


@pytest.fixture(scope="session")
def team_file() -> TeamFile:
    return TeamFile.load(ROOT / "my_teams.txt")


@pytest.fixture(scope="session")
def sand(team_file):
    return team_file.get("Sand")


@pytest.fixture(scope="session")
def pest(team_file):
    return team_file.get("Pest Control")


@pytest.fixture(scope="session")
def mini_stats() -> UsageStats:
    raw = json.loads((DATA / "mini_chaos.json").read_text())
    return UsageStats.from_chaos(StatsSource("gen9championsvgc2026regmc", "2026-11", 1630), raw)


@pytest.fixture(scope="session")
def dex_md():
    from teamfinder.dex import Dex
    return Dex.load("gen9championsvgc2026regmd")


@pytest.fixture(scope="session")
def dex_mc():
    from teamfinder.dex import Dex
    return Dex.load("gen9championsvgc2026regmc")
