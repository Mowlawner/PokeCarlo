from pathlib import Path

import pytest

from teamfinder.config import ConfigError, RunConfig, resolve_build_around
from teamfinder.constraints import Constraints
from teamfinder.teams import PokemonSet, TeamFile

CONFIGS = Path(__file__).resolve().parent.parent / "configs"


def test_example_configs_load(team_file):
    for p in sorted(CONFIGS.glob("*.toml")):
        cfg = RunConfig.load(p, team_file)
        assert cfg.spec.sim_format.startswith("gen9champions")


def test_config_fields(team_file):
    cfg = RunConfig.load(CONFIGS / "normal_no_top10.toml", team_file)
    c = cfg.constraints
    assert (c.allowed_types, c.exclude_top_n, c.min_megas, c.type_forme) == (frozenset({"Normal"}), 10, 2, "base")
    assert (cfg.seed, cfg.prior_free_rate, cfg.spec.game_type) == (7, 0.2, "doubles")
    singles = RunConfig.load(CONFIGS / "triple_mega_singles.toml", team_file)
    assert singles.spec.sim_format == "gen9championsbssregmd" and singles.constraints.min_megas == 3


def test_build_around_references(team_file, sand):
    out = resolve_build_around(["Sand/Tyranitar", "Heatran", sand.sets[2].to_showdown()], team_file)
    assert isinstance(out[0], PokemonSet) and out[0].key() == sand.sets[0].key()
    assert out[1] == "Heatran"
    assert out[2].key() == sand.sets[2].key()
    with pytest.raises(ConfigError):
        resolve_build_around(["Sand/Pikachu"], team_file)


def test_unknown_keys_rejected():
    with pytest.raises(ConfigError):
        RunConfig.from_dict({"constraint": {}})
    with pytest.raises(ConfigError):
        RunConfig.from_dict({"generation": {"seeds": 3}})
    with pytest.raises(KeyError):
        RunConfig.from_dict({"format": "triples"})
    with pytest.raises(ConfigError):
        RunConfig.from_dict({"generation": {"prior_free_rate": 2}})


def test_cli_flags_merge_with_config(team_file):
    cfg = RunConfig.load(CONFIGS / "normal_no_top10.toml", team_file)
    merged = cfg.with_constraints(Constraints(exclude_top_n=20, required_moves=frozenset({"Fake Out"})))
    assert merged.constraints.exclude_top_n == 20          # stricter wins
    assert merged.constraints.allowed_types == {"Normal"}  # kept from the file
    assert merged.constraints.required_moves == {"Fake Out"}


def test_team_file_append_preserves_existing_text(tmp_path, team_file, sand):
    p = tmp_path / "teams.txt"
    original = (Path(team_file.path)).read_text()
    p.write_text(original)
    tf = TeamFile.load(p)
    from dataclasses import replace
    tf.append([replace(sand, name="Copy", folder="Generated")])
    text = p.read_text()
    assert text.startswith(original)
    again = TeamFile.load(p)
    assert [t.name for t in again.teams] == [t.name for t in team_file.teams] + ["Copy"]
    assert again.get("Copy").folder == "Generated" and again.get("Copy").key() == sand.key()
