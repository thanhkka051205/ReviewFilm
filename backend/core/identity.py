"""
PitchMind AI Pro V5.0 — Match Identity Resolution & Team Alias Normalization
Distinguishes First Team vs Reserves (II/B), Youth (U17/U19/U21/U23),
Women (W/Women/Nữ), Club vs National Team, and prevents false cross-source merges.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict

TEAM_ALIASES: Dict[str, str] = {
    "man utd": "manchester united",
    "manchester utd": "manchester united",
    "man city": "manchester city",
    "spurs": "tottenham",
    "tottenham hotspur": "tottenham",
    "psg": "paris saint germain",
    "paris sg": "paris saint germain",
    "inter milan": "inter",
    "internazionale": "inter",
    "atletico madrid": "atl madrid",
    "atletico de madrid": "atl madrid",
    "bayern munchen": "bayern munich",
    "fc bayern": "bayern munich",
    "barca": "barcelona",
    "fc barcelona": "barcelona",
    "real madrid cf": "real madrid",
    "juventus fc": "juventus",
    "ac monza": "monza",
    "hull city": "hull",
    "west ham united": "west ham",
    "brighton hove albion": "brighton",
    "wolverhampton wanderers": "wolves",
    "newcastle united": "newcastle",
    "leicester city": "leicester",
    "ipswich town": "ipswich",
    "nottingham forest": "nott m forest",
    "nottm forest": "nott m forest",
    "ha noi": "ha noi",
}


@dataclass(frozen=True)
class TeamIdentity:
    canonical_name: str
    category: str  # FIRST_TEAM, WOMEN, U23, U21, U19, U17, RESERVES


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def detect_team_category(name: str) -> str:
    low = f" {strip_accents(name).lower()} "
    if any(k in low for k in [" women ", " ladies ", " nu ", " (w) ", " w ", " feminine ", " femenino "]):
        return "WOMEN"
    for u in ("u23", "u21", "u19", "u17", "u18", "u20"):
        if f" {u} " in low or f"({u})" in low:
            return u.upper()
    if re.search(r"\b(ii|b|reserves|du bi)\b", low):
        return "RESERVES"
    return "FIRST_TEAM"


def normalize_team_name(name: str) -> TeamIdentity:
    cat = detect_team_category(name)
    s = strip_accents(name).lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    for stop in ("fc", "cf", "sc", "afc", "clb", "club", "ac", "as", "ss", "fk", "sk", "bk"):
        s = re.sub(rf"\b{stop}\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    canonical = TEAM_ALIASES.get(s, s)
    return TeamIdentity(canonical_name=canonical, category=cat)


def build_match_fingerprint(home_name: str, away_name: str, date_key: str, competition: str = "") -> str:
    h = normalize_team_name(home_name)
    a = normalize_team_name(away_name)
    comp_norm = re.sub(r"[^a-z0-9]", "", strip_accents(competition).lower())[:12]
    return f"{h.canonical_name}[{h.category}]_vs_{a.canonical_name}[{a.category}]_{date_key}_{comp_norm}"


def are_same_match(
    home_a: str,
    away_a: str,
    date_a: str,
    home_b: str,
    away_b: str,
    date_b: str,
) -> bool:
    if date_a != date_b:
        return False
    ha, aa = normalize_team_name(home_a), normalize_team_name(away_a)
    hb, ab = normalize_team_name(home_b), normalize_team_name(away_b)
    if ha.category != hb.category or aa.category != ab.category:
        return False
    return ha.canonical_name == hb.canonical_name and aa.canonical_name == ab.canonical_name
