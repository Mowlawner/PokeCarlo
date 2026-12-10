"""Non-ASCII species names (Farfetch'd, Sirfetch'd) must survive every file and subprocess hop on any OS locale."""

from __future__ import annotations

from teamfinder.battle import policy_context
from teamfinder.formats import get_format

from .conftest import needs_showdown

pytestmark = needs_showdown


def test_apostrophe_species_are_not_mojibake():
    ctx = policy_context(get_format("doubles-md"))
    names = {c.species for c in ctx.prior.candidates.values() if "fetch" in c.species}
    assert names, "expected Farfetch'd / Sirfetch'd in the pool"
    for n in names:
        assert n.isascii() is False and "\u00e2" not in n and n[-2] == "\u2019", n
    assert all(ctx.dex.species.get(__import__("teamfinder.dex", fromlist=["to_id"]).to_id(n)) for n in names)
