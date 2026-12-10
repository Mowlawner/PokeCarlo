"""Pikalytics importer, cache, config wiring and comparison - all on cached sample pages
(tests/data/pikalytics, copied from the real /ai/ endpoints), never the live site."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from teamfinder import pikalytics as pk
from teamfinder import statscompare
from teamfinder.config import ConfigError, RunConfig
from teamfinder.formats import get_format
from teamfinder.stats import Spread, cite, load_usage, stats_record

D = Path(__file__).parent / "data" / "pikalytics"
FMT = "gen9championsvgc2026regmd"
SPECIES = ("Incineroar", "Froslass", "Tatsugiri")


def _text(name: str) -> str:
    return (D / f"{name}.md").read_text(encoding="utf-8")


def fake_getter(calls: list | None = None):
    """Serves the sample pages; anything else is a 404, like a species the site lacks."""
    def get(url: str) -> str:
        if calls is not None:
            calls.append(url)
        leaf = url.rsplit("/", 1)[1]
        if leaf == FMT:
            return _text("index_regmd")
        if leaf in SPECIES:
            return _text(leaf)
        raise pk.PikalyticsError(f"{url}: HTTP 404")
    return get


@pytest.fixture
def client(tmp_path):
    sleeps: list[float] = []
    now = [0.0]
    c = pk.Client(tmp_path, getter=fake_getter(), sleep=sleeps.append, clock=lambda: now[0])
    c.sleeps = sleeps
    return c


@pytest.fixture
def spec():
    return get_format("doubles-md").with_stats(source="pikalytics")


@pytest.fixture
def built(client, spec, mini_stats):
    index, pages, missing = pk.fetch_all(client, FMT, only=set(SPECIES) | {"Heatran"})
    stone_map, desc = pk.make_stone_map(None, mini_stats, set(index.team_formes))
    return pk.assemble(spec, index, pages, missing, mini_stats, stone_map, desc), pages, index


# ---- parsing -----------------------------------------------------------------------

def test_parse_index():
    idx = pk.parse_index(_text("index_regmd"))
    assert idx.format == FMT and idx.format_name == "Pokemon Champions VGC 2026 Reg M-D"
    assert idx.data_updated == "2026-12-09"
    assert len(idx.rows) == 50
    top = idx.rows[0]
    assert (top.rank, top.name) == (1, "Rillaboom") and top.usage == pytest.approx(0.5034)
    assert "Heatran-Mega" in idx.team_formes


def test_parse_index_accepts_ties_and_rejects_dropped_rows():
    row = "| {r} | **{n}** | 10.00% | 50% | {rec} | [View](https://x) | [AI](https://x) |"
    head = "- **Format Code**: `{f}`\n- **Format**: Fmt\n- **Data Updated**: 2026-01-01\n".format(f=FMT)
    good = head + "\n".join([row.format(r=1, n="A", rec="10-9-1"), row.format(r=2, n="B", rec="5-6")])
    assert [r.losses for r in pk.parse_index(good).rows] == [9, 6]
    bad = good + "\n| 3 | **C** | 9% | 50% | garbled | [View](https://x) |"
    with pytest.raises(pk.PikalyticsError, match="parsed 2 of 3"):
        pk.parse_index(bad)


def test_parse_species():
    p = pk.parse_species(_text("Incineroar"))
    assert p.name == "Incineroar" and p.format == FMT and p.data_updated == "2026-12-09"
    assert p.games == 4436 + 4823
    assert p.moves["fakeout"] == pytest.approx(0.99007)
    assert 3.5 < sum(p.moves.values()) < 4.0               # P(move in set), like Smogon's
    assert p.items["sitrusberry"] == pytest.approx(0.64406)
    assert list(p.teammates)[:2] == ["Rillaboom", "Basculegion"] and len(p.teammates) == 6
    assert p.top_spread == ("Careful", (32, 0, 14, 0, 20, 0), pytest.approx(0.111))


def test_parse_species_rejects_unknown_layout():
    with pytest.raises(pk.PikalyticsError):
        pk.parse_species("<html>not markdown</html>")


# ---- politeness: cache, delay, user agent ------------------------------------------

def test_cache_means_no_refetch_and_records_fetch_date(tmp_path):
    calls: list[str] = []
    c1 = pk.Client(tmp_path, getter=fake_getter(calls), sleep=lambda s: None)
    first = c1.species(FMT, "Incineroar")
    assert not first.from_cache and first.fetched.startswith("20") and "T" in first.fetched   # ISO fetch time
    c2 = pk.Client(tmp_path, getter=fake_getter(calls), sleep=lambda s: None)    # a "re-run"
    again = c2.species(FMT, "Incineroar")
    assert again.from_cache and again.text == first.text and again.fetched == first.fetched
    assert len(calls) == 1 and c2.network_requests == 0
    meta = next((tmp_path / "pikalytics").glob("*Incineroar.json"))
    assert json.loads(meta.read_text())["url"].endswith(f"/ai/pokedex/{FMT}/Incineroar")


def test_one_request_per_page_with_delay(client):
    pk.fetch_all(client, FMT, only=set(SPECIES))
    assert client.network_requests == 1 + len(SPECIES)             # index + one per species
    assert len(client.sleeps) == client.network_requests - 1       # a pause before every request but the first
    assert all(s >= 1.0 for s in client.sleeps)                    # clock is frozen, so the full delay each time


def test_delay_floor_and_generic_user_agent(monkeypatch, tmp_path):
    assert pk.Client(tmp_path, min_delay=0.0).min_delay >= 1.0
    sent = {}

    def fake_fetch(req, timeout):
        sent.update(req.header_items())
        return "x"
    monkeypatch.setattr(pk, "_fetch_request", fake_fetch)
    pk._http_get("https://www.pikalytics.com/ai/pokedex/x", pk.USER_AGENT)
    ua = sent["User-agent"]
    assert ua.startswith("teamfinder-stats-importer/")
    import getpass
    assert getpass.getuser().lower() not in ua.lower() and "@" not in ua      # nothing personal


def test_missing_page_is_reported_not_fatal(client):
    index, pages, missing = pk.fetch_all(client, FMT, only={"Incineroar", "Heatran"})
    assert set(pages) == {"Incineroar"} and missing == ["Heatran"]


# ---- assembly into Smogon-shaped stats ---------------------------------------------

def test_species_split_into_base_and_mega_formes(built):
    stats, pages, _ = built
    mega, base = stats.get("Froslass-Mega"), stats.get("Froslass")
    assert mega.items == {"froslassite": 1.0}
    assert mega.usage == pytest.approx(0.19 * 0.9995, rel=0.05)         # species usage x stone share
    assert mega.usage + base.usage == pytest.approx(pages["Froslass"].usage)
    assert base.items == {"focussash": pytest.approx(1.0)}              # the non-stone items, renormalised
    assert list(stats.species.values()) == sorted(stats.species.values(), key=lambda u: -u.usage)


def test_ids_match_smogon_keys(built, mini_stats):
    stats, *_ = built
    inc = stats.get("Incineroar")
    assert set(inc.moves) & set(mini_stats.get("Incineroar").moves) >= {"fakeout", "flareblitz", "partingshot"}
    assert "intimidate" in inc.abilities and "sitrusberry" in inc.items


def test_fallback_to_smogon_for_spreads_and_teammates(built, mini_stats):
    stats, *_ = built
    inc = stats.get("Incineroar")
    assert inc.spreads == mini_stats.get("Incineroar").spreads            # Pikalytics has one spread; Smogon fills in
    assert inc.field_sources["spreads"] == "smogon"
    assert inc.field_sources["teammates"] == "pikalytics (top 6) over smogon"
    assert inc.teammates["Rillaboom"] == pytest.approx(0.6721)           # Pikalytics' six values win ...
    assert set(mini_stats.get("Incineroar").teammates) <= set(inc.teammates)   # ... and Smogon's wider table stays
    assert inc.field_sources["moves"] == "pikalytics"


def test_species_unknown_to_smogon_uses_pikalytics_top_spread(built):
    stats, *_ = built
    tat = stats.get("Tatsugiri")
    assert tat.field_sources["spreads"] == "pikalytics (top spread only)"
    assert list(tat.spreads) == [Spread("Timid", (2, 0, 0, 32, 0, 32))]
    assert tat.field_sources["teammates"] == "pikalytics (top 6 only)" and len(tat.teammates) <= 7
    assert tat.field_sources["checks"] == "none" and tat.checks == {}


def test_partner_teammates_are_split_by_their_mega_share(built):
    stats, pages, _ = built
    # Froslass is a loaded species; as a teammate it would be split, here Incineroar's partners are base names
    assert "Rillaboom" in stats.get("Incineroar").teammates
    assert "Heatran" in stats.get("Froslass-Mega").teammates                 # Froslass's own partner list


def test_provenance_records_source_dates_and_fields(built):
    stats, *_ = built
    pv = stats.provenance
    json.dumps(pv)                                                          # must be serialisable for run results
    assert pv["source"] == "pikalytics" and pv["format"] == FMT
    assert pv["format_name"] == "Pokemon Champions VGC 2026 Reg M-D"
    assert pv["data_updated"] == "2026-12-09" and pv["missing_pages"] == ["Heatran"]
    assert pv["fallback"] == "gen9championsvgc2026regmc 2026-11 @1630"
    assert pv["field_sources"]["spreads"] == {"smogon": 1, "pikalytics (top spread only)": 4}   # only Incineroar is in the mini fallback
    assert "Incineroar" in pv["fell_back_to_smogon"]["spreads"]
    assert "tera types (n/a in Champions)" in pv["not_available"]


def test_attribution_names_pikalytics_and_the_format(built):
    stats, *_ = built
    for text in (stats.provenance["attribution"], cite(stats.provenance)):
        assert "According to Pikalytics" in text and "Pokemon Champions VGC 2026 Reg M-D" in text
        assert "Smogon" in text and "2026-11" in text                       # and says what fell back


def test_revealed_rate_pages_are_rescaled_and_flagged(client, spec, mini_stats):
    index, pages, missing = pk.fetch_all(client, FMT, only={"Incineroar"})
    pages["Incineroar"].moves = {k: v * 0.45 for k, v in pages["Incineroar"].moves.items()}   # an M-C style page
    sm, desc = pk.make_stone_map(None, mini_stats)
    stats = pk.assemble(spec, index, pages, missing, mini_stats, sm, desc)
    inc = stats.get("Incineroar")
    assert sum(inc.moves.values()) == pytest.approx(4.0, abs=0.7) and max(inc.moves.values()) <= 1.0
    assert stats.provenance["moves_rescaled"] == ["Incineroar"]
    assert inc.field_sources["moves"] == "pikalytics (rescaled to P(in set))"


# ---- Mega mapping ------------------------------------------------------------------

def test_stone_map_prefers_dex_then_smogon_then_team_names(mini_stats):
    dex = SimpleNamespace(items={
        "froslassite": {"id": "froslassite", "megaStone": {"Froslass": "Froslass-Mega"}},
        "tatsugirinite": {"id": "tatsugirinite", "megaStone": {   # one stone, three base formes
            "Tatsugiri": "Tatsugiri-Curly-Mega", "Tatsugiri-Droopy": "Tatsugiri-Droopy-Mega",
            "Tatsugiri-Stretchy": "Tatsugiri-Stretchy-Mega"}},
        "leftovers": {"id": "leftovers", "megaStone": None}})
    f, desc = pk.make_stone_map(dex)
    assert desc == "dex" and f("froslassite", "Froslass") == "Froslass-Mega" and f("leftovers", "Froslass") is None
    assert f("tatsugirinite", "Tatsugiri") == "Tatsugiri-Curly-Mega"      # the page's own species, not the last Mega
    f, _ = pk.make_stone_map(None, mini_stats)
    assert f("tyranitarite", "Tyranitar") == "Tyranitar-Mega"                   # taken from Smogon's own Mega entry
    assert f("charizarditey", "Charizard") == "Charizard-Mega-Y"
    f, _ = pk.make_stone_map(None, None, {"Heatran-Mega", "Garchomp-Mega-Z", "Garchomp-Mega"})
    assert f("heatranite", "Heatran") == "Heatran-Mega" and f("garchompitez", "Garchomp") == "Garchomp-Mega-Z"
    assert f("eviolite", "Eevee") is None and f("leftovers", "Heatran") is None


def test_ambiguous_mega_name_is_flagged_as_a_guess():
    f, _ = pk.make_stone_map(None, None, {"Tatsugiri-Curly-Mega", "Tatsugiri-Droopy-Mega"})
    assert f("tatsugirinite", "Tatsugiri") == "Tatsugiri-Mega" and f.guessed == {"Tatsugiri-Mega"}


# ---- source selection / config -----------------------------------------------------

def test_config_selects_stats_source():
    assert RunConfig.from_dict({}).spec.stats_source == "smogon"            # default unchanged
    cfg = RunConfig.from_dict({"format": "doubles-md", "stats_source": "pikalytics"})
    assert cfg.spec.stats_source == "pikalytics" and cfg.spec.pikalytics_format == FMT
    assert cfg.spec.stats.format == "gen9championsvgc2026regmc"             # the Smogon fallback
    with pytest.raises(ConfigError, match="stats_source"):
        RunConfig.from_dict({"stats_source": "bogus"})


def test_singles_stay_on_smogon_even_if_pikalytics_requested(monkeypatch, mini_stats):
    from teamfinder import stats as stats_mod
    spec = get_format("singles-md").with_stats(source="pikalytics")
    assert spec.pikalytics_format is None
    stats_mod._load_cache.clear()
    monkeypatch.setattr(stats_mod.UsageStats, "load", classmethod(lambda cls, src, *a, **k: mini_stats))
    mini_stats.provenance = {"source": "smogon", "attribution": "Smogon usage stats", "fetched": "2026-12-09"}
    got = load_usage(spec)
    assert got.provenance["source"] == "smogon" and got.provenance["requested_source"] == "pikalytics"
    assert "no data" in got.provenance["note"]
    stats_mod._load_cache.clear()


def test_load_usage_from_cache_dir_without_network(monkeypatch, tmp_path, spec, mini_stats):
    from teamfinder import stats as stats_mod
    stats_mod._load_cache.clear()
    monkeypatch.setattr(stats_mod.UsageStats, "load", classmethod(lambda cls, src, *a, **k: mini_stats))
    c = pk.Client(tmp_path, getter=fake_getter(), sleep=lambda s: None)
    stats = pk.load(spec, client=c, only=set(SPECIES))
    assert stats.provenance["fallback"].startswith("gen9championsvgc2026regmc")
    assert stats.get("Incineroar") is not None and stats.n_battles > 10_000
    stats_mod._load_cache.clear()


def test_stats_record_is_json_with_citation(monkeypatch, built, spec):
    from teamfinder import stats as stats_mod
    stats, *_ = built
    stats_mod._load_cache.clear()
    monkeypatch.setitem(stats_mod._load_cache, (spec.sim_format, spec.stats, "pikalytics"), stats)
    rec = stats_record(spec)
    json.dumps(rec)
    assert rec["stats_source"] == "pikalytics" and "According to Pikalytics" in rec["citation"]
    stats_mod._load_cache.clear()


# ---- comparison --------------------------------------------------------------------

def test_spearman():
    assert statscompare.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert statscompare.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert statscompare.spearman([1, 2, 2, 4], [1, 2, 3, 4]) == pytest.approx(0.949, abs=0.001)


def test_species_of_folds_megas_and_forms():
    known = {"Floette-Eternal", "Garchomp", "Ninetales-Alola"}
    assert statscompare.species_of("Garchomp-Mega-Z", known) == "Garchomp"
    assert statscompare.species_of("Floette-Mega", known) == "Floette-Eternal"
    assert statscompare.species_of("Ninetales-Alola", known) == "Ninetales-Alola"


def test_compare_against_smogon(client, mini_stats):
    index, pages, _ = pk.fetch_all(client, FMT, only=set(SPECIES))
    cmp = statscompare.compare(index, pages, mini_stats, "mini")
    assert cmp.shared == ["Incineroar"]                   # the only sample page that mini_stats also has
    assert 0.0 <= cmp.move_top3_overlap <= 1.0 and cmp.pk_move_sum > 3.0
    assert any("Spearman" in line for line in cmp.lines())


def test_newly_legal_lists_species_smogon_m_c_never_saw(client, mini_stats):
    index, pages, _ = pk.fetch_all(client, FMT, only=set(SPECIES))
    nl = statscompare.newly_legal(index, pages, mini_stats)
    names = [n for n, *_ in nl.species]
    assert {"Heatran", "Latias", "Latios"} <= set(names) and "Rillaboom" not in names
    assert nl.targets["Heatran"][0] == 3 and nl.targets["Latios"][0] == 29
    assert "Heatran-Mega" in nl.formes and "Latias-Mega" in nl.formes


# ---- hybrid source -----------------------------------------------------------------

from .conftest import needs_showdown  # noqa: E402


def _hybrid(tmp_path, mini_stats, monkeypatch):
    from teamfinder import stats as stats_mod
    monkeypatch.setattr(stats_mod.UsageStats, "load", classmethod(lambda cls, src, *a, **k: mini_stats))
    served = SPECIES + ("Regirock",)

    def getter(url):
        leaf = url.rsplit("/", 1)[1]
        if leaf == FMT:
            return _text("index_regmd")
        if leaf in served:
            return _text(leaf)
        raise pk.PikalyticsError(f"{url}: HTTP 404")
    c = pk.Client(tmp_path, getter=getter, sleep=lambda s: None)
    spec = get_format("doubles-md").with_stats(source="hybrid")
    return pk.load(spec, client=c, hybrid=True), spec


def test_hybrid_keeps_smogon_entries_scaled_below_pikalytics_50(tmp_path, mini_stats, monkeypatch):
    stats, _ = _hybrid(tmp_path, mini_stats, monkeypatch)
    pv = stats.provenance
    src = pv["species_sources"]
    assert pv["source"] == "hybrid" and set(src) == set(stats.species)          # every forme is logged
    assert src["Incineroar"] == "pikalytics" and src["Froslass-Mega"] == "pikalytics"
    assert src["Regirock"] == "pikalytics (outside top 50)"                      # M-D newcomer below the cut
    smogon_only = [f for f, v in src.items() if v.startswith("smogon M-C")]
    assert {"Sneasler", "Tyranitar-Mega", "Gholdengo"} <= set(smogon_only) and "Incineroar" not in smogon_only
    cap = pk.parse_index(_text("index_regmd")).rows[49].usage                    # Pikalytics #50
    assert max(stats.get(f).usage for f in smogon_only) <= 0.9 * cap + 1e-12
    assert stats.get("Regirock").usage <= 0.9 * cap
    ratio = {f: stats.get(f).usage / mini_stats.get(f).usage for f in smogon_only}
    assert max(ratio.values()) - min(ratio.values()) < 1e-9                       # one scale: order preserved
    assert pv["smogon_only"]["usage_scale"] == pytest.approx(next(iter(ratio.values())))
    # the Smogon data itself is untouched apart from usage
    assert stats.get("Sneasler").moves == mini_stats.get("Sneasler").moves
    assert stats.get("Sneasler").spreads == mini_stats.get("Sneasler").spreads
    assert stats.get("Sneasler").field_sources["species"].startswith("smogon M-C (usage x")


def test_hybrid_pikalytics_species_outrank_the_smogon_ones(tmp_path, mini_stats, monkeypatch):
    stats, _ = _hybrid(tmp_path, mini_stats, monkeypatch)
    by_species: dict[str, float] = {}
    for f, u in stats.species.items():
        by_species[f.split("-")[0]] = by_species.get(f.split("-")[0], 0.0) + u.usage     # species-level, Megas folded
    pk_species = ("Incineroar", "Froslass", "Tatsugiri")
    pk_min = min(by_species[s] for s in pk_species)
    others = {s: v for s, v in by_species.items() if s not in pk_species + ("Regirock",)}
    assert others and all(v < pk_min for v in others.values())


def test_hybrid_log_attribution_and_json(tmp_path, mini_stats, monkeypatch):
    stats, spec = _hybrid(tmp_path, mini_stats, monkeypatch)
    pv = stats.provenance
    json.dumps(pv)
    text = cite(pv)
    assert "According to Pikalytics" in text and "Pokemon Champions VGC 2026 Reg M-D" in text and "Smogon" in text
    assert pv["source_counts"]["pikalytics (outside top 50)"] == 1
    assert pv["source_counts"]["smogon M-C"] == pv["smogon_only"]["formes"]


def test_hybrid_is_selectable_and_singles_still_use_smogon(monkeypatch, mini_stats):
    from teamfinder import stats as stats_mod
    assert RunConfig.from_dict({"stats_source": "hybrid"}).spec.stats_source == "hybrid"
    stats_mod._load_cache.clear()
    monkeypatch.setattr(stats_mod.UsageStats, "load", classmethod(lambda cls, src, *a, **k: mini_stats))
    mini_stats.provenance = {"source": "smogon", "attribution": "Smogon usage stats", "fetched": "2026-12-09"}
    got = load_usage(get_format("singles-md").with_stats(source="hybrid"))
    assert got.provenance["source"] == "smogon" and got.provenance["requested_source"] == "hybrid"
    stats_mod._load_cache.clear()


def test_newcomer_species_are_those_off_both_lists(client, mini_stats):
    index, pages, _ = pk.fetch_all(client, FMT, only=set(SPECIES))
    new = pk.newcomer_species(index, pages, mini_stats)
    assert {"Regirock", "Cobalion"} <= set(new)
    assert "Heatran" not in new and "Tatsugiri" not in new and "Incineroar" not in new   # listed, or in Smogon


@needs_showdown
def test_tatsugiri_mega_resolves_on_the_real_dex(dex_md):
    f, desc = pk.make_stone_map(dex_md)
    assert desc == "dex" and f("tatsugirinite", "Tatsugiri") == "Tatsugiri-Curly-Mega"
    assert dex_md.species["tatsugiricurlymega"]["outOfBattle"] == "Tatsugiri"


def test_hybrid_adds_missing_megas_of_covered_species_at_small_share(tmp_path, mini_stats, monkeypatch):
    from dataclasses import replace
    from teamfinder.stats import UsageStats
    # Incineroar is covered by Pikalytics; give Smogon a Mega for it that Pikalytics' top-10 items cannot show
    extra = replace(mini_stats.get("Tyranitar-Mega"), name="Incineroar-Mega", usage=0.05)
    smogon = UsageStats(mini_stats.source, mini_stats.n_battles, {**mini_stats.species, "Incineroar-Mega": extra},
                        dict(mini_stats.provenance))
    stats, _ = _hybrid(tmp_path, smogon, monkeypatch)
    src = stats.provenance["species_sources"]
    assert src["Incineroar-Mega"].startswith("smogon M-C") and "Mega missing" in src["Incineroar-Mega"]
    assert stats.provenance["smogon_only"]["mega_fill"] == ["Incineroar-Mega"]
    assert src["Incineroar"] == "pikalytics"                               # the species itself stays Pikalytics
    cap = pk.parse_index(_text("index_regmd")).rows[49].usage
    assert stats.get("Incineroar-Mega").usage <= 0.9 * cap + 1e-12 < stats.get("Incineroar").usage
    assert stats.get("Incineroar-Mega").items == extra.items               # its own Smogon data, untouched
