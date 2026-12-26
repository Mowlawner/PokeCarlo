"""Readable Showdown usernames for bot players: `<team tag> <policy> <suffix>`, at most 18 characters.

    PestCtl gr k2a7     Sand sd1 k2a8     Bdrl#142 gr w1b0

The team tag is a short name (known teams have fixed tags; other names are abbreviated; unnamed optimizer candidates
get `<Mega or lead abbreviation>#<candidate number>`). The suffix is a per-process token plus a per-player serial in
base 36, so two players in different workers never share a Showdown userid; the runner also retries with a new token
if the server reports a taken name. `describe` gives the full identity to log next to each username.
"""

from __future__ import annotations

import random
import re
import string

MAX_LEN = 18
B36 = string.digits + string.ascii_lowercase

TEAM_TAGS = {
    "pest control": "PestCtl", "sand": "Sand", "top 1": "Top1", "blastoise salamence": "BlastSala",
    "gengar perish": "GengarPer", "charizard tailwind": "CharTail", "raichu salamence": "RaichSala",
    "archaludon rain": "ArchRain", "staraptor raichu": "StarRaich", "volcarona glimmora": "VolcGlim",
    "golisopod raichu": "GoliRaich", "sun tr": "SunTR", "tailroom": "Tailroom", "snow": "Snow",
}
POLICY_TAGS = {
    # every policy has its own tag (tests/test_names.py fails on a collision); tags are at most 4 characters
    "random": "rnd", "greedy": "gr", "greedy-argmax": "gra", "greedy-switchy": "grs", "greedy-protective": "grp",
    "greedy-noprotect": "grn", "greedy-mode": "grm", "greedy-oldlead": "gro", "greedy-rp": "grr", "greedy-mt": "grt",
    "search": "sr", "search-d1": "sd1", "search-d1-mode": "sdm", "search-d1-rp": "sdr", "search-d1-labopp": "sdl",
    "search-d1-lab": "sdb", "search-d1-noally": "sdn", "search-d1-allycost": "sdc", "search-d1-allystay": "sds", "search-d1-allystay-ko": "sko", "search-d1-allystay-flat": "sfl", "search-d1-allystay-choice": "sch", "search-d1-allystay-nochoice": "snc", "search-d1-allystay-revenge": "srv", "search-d1-allystay-norevenge": "snr", "search-d1-allystay-sgsupport": "sgs", "search-d1-forced": "sdf", "search-d1-mt": "smt", "search-d1-bw": "sbw", "search-d1-mtbw": "smw",
    "greedy-labopp": "grl", "greedy-mt-labmd-ours": "gmo", "greedy-mt-labmd-opp": "gmp", "search-d1-allystay-labopp": "sal", "search-d1-allystay-labours": "sao", "search-d1-simprev": "sdp", "search-d1-weak": "sdk", "search-d1-megacmp": "smc",
    "search-pos": "sp", "search-minimax": "sm", "search-wide": "sw",
    "mcts": "mcts", "mcts-fast": "mcf", "mcts-deep": "mcd", "mcts-search": "mcs", "mcts-closed": "mcc"}
NOT_MEGA_STONES = {"eviolite"}
CANDIDATE = re.compile(r"^(g\d+-\d+|opp\d+-\d+|stream-\d+(?:-[a-z]+)?|cand\w*|\s*)$", re.I)


def b36(n: int, width: int = 2) -> str:
    out = ""
    while n:
        n, r = divmod(n, 36)
        out = B36[r] + out
    return out.rjust(width, "0")[-width:]


def new_process_token() -> str:
    """Two characters that tell this process's players apart from other processes' (random unless a pool sets it)."""
    return random.SystemRandom().choice(B36) + random.SystemRandom().choice(B36)


def abbreviate(species: str, n: int = 4) -> str:
    """First letter plus the following consonants: Beedrill -> Bdrl, Dragonite -> Drgn."""
    base = re.sub(r"[^A-Za-z]", "", species.split("-")[0])
    if not base:
        return "Mon"
    out = base[0].upper() + "".join(c for c in base[1:] if c.lower() not in "aeiou")[: n - 1]
    return out if len(out) >= 3 else base[:n].capitalize()


def policy_tag(label: str | None) -> str:
    if not label:
        return "bot"
    return POLICY_TAGS.get(label) or "".join(w[0] for w in re.split(r"[-_ ]", label) if w)[:4] or "bot"


def _mega_species(team) -> str | None:
    for s in team.sets:
        item = (s.item or "").replace(" ", "").lower()
        if item.endswith("ite") and item not in NOT_MEGA_STONES:
            return s.species
    return None


def team_tag(team) -> str:
    """Short readable tag for a team (without symbols other than the candidate '#')."""
    raw = re.sub(r"\(.*?\)", "", team.name or "").strip()
    if raw.lower() in TEAM_TAGS:
        return TEAM_TAGS[raw.lower()]
    if CANDIDATE.match(raw) and team.sets:
        digits = re.findall(r"\d+", raw)
        num = int(digits[-1]) if digits else sum(map(ord, team.key().__repr__())) % 1000
        return f"{abbreviate(_mega_species(team) or team.sets[0].species)}#{num}"
    words = re.findall(r"[A-Za-z0-9]+", raw)
    if not words:
        return "Team"
    if len(words) == 1:
        return words[0][:9]
    return (words[0][:5] + words[1][:4]) if not words[0].isdigit() else "".join(words)[:9]


def username(team, policy_label: str | None, token: str, serial: int) -> str:
    pol, suffix = policy_tag(policy_label), token + b36(serial)
    room = MAX_LEN - len(pol) - len(suffix) - 2
    return f"{team_tag(team)[:room]} {pol} {suffix}"


def describe(team, policy_label: str | None) -> dict:
    """The full identity behind a username, for logs and the --rooms lines."""
    full = f"{team.folder}/{team.name}" if getattr(team, "folder", None) else (team.name or "?")
    return {"id": full, "policy": policy_label or "?", "members": ", ".join(s.species for s in team.sets)}
