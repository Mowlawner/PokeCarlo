"""The singles opponent pool: stored file is well formed, legal-looking, split in thirds, and the species-name mapper works."""
import json

from teamfinder import singlespool as sp


def test_norm_species():
    assert sp.norm_species("Heat Rotom") == "Rotom-Heat"
    assert sp.norm_species("Hisuian Goodra") == "Goodra-Hisui"
    assert sp.norm_species("Aegislash (Shield Forme)") == "Aegislash"
    assert sp.norm_species("Basculegion (Male)") == "Basculegion"
    assert sp.norm_species("Basculegion (Female)") == "Basculegion-F"
    assert sp.norm_species("Mega Lucario Z") == "Lucario"
    assert sp.norm_species("Maushold (Family of Four)") == "Maushold"


def test_split_is_a_third():
    parts = [sp.split_of(i) for i in range(30)]
    assert parts.count(sp.HELD_OUT) == 10 and parts.count(sp.SELECT) == 20


def test_stored_pool():
    raw = json.loads(sp.POOL_JSON.read_text(encoding="utf-8"))
    assert raw["format"] == "gen9championsbssregmd" and not raw["rejected"]
    kinds = {t["kind"] for t in raw["teams"]}
    assert kinds == {"synthetic", "real"}
    names = [t["name"] for t in raw["teams"]]
    assert len(names) == len(set(names)) >= 40
    held = [t for t in raw["teams"] if t["split"] == sp.HELD_OUT]
    assert 0.25 < len(held) / len(raw["teams"]) < 0.4
    assert all(t["source"] for t in raw["teams"])
    assert len(sp.load(sp.HELD_OUT)) == len(held)
    assert all(len(t.sets) == 6 for t in sp.load())
