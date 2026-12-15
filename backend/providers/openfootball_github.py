"""Free public-domain football fixtures and results from GitHub (openfootball/football.json).
No API key required. Auto-updated daily at 05:00 UTC upstream.
Provides schedules and real historical results for form/Dixon-Coles modeling, never synthetic odds.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.request import Request, urlopen

from backend.core.history import add_history
from backend.core.identity import normalize_team_name
from backend.providers.base import ProviderHealth
from backend.providers.feeds import event, utcnow
from backend.providers.issues import describe
from backend.providers.scoreboard import attach, load_board

RAW_BASE = "https://raw.githubusercontent.com/openfootball/football.json/master"
WEB_BASE = "https://github.com/openfootball/football.json/blob/master"

GITHUB_HEALTH = ProviderHealth(
    "openfootball_github",
    "GitHub • openfootball/football.json",
    ["fixtures", "FT", "HT", "history"],
)

# Map PitchMind divisions to (openfootball file code, Vietnamese league label)
GITHUB_LEAGUES: Dict[str, Tuple[str, str]] = {
    "E0": ("en.1.json", "Anh · Premier League"),
    "E1": ("en.2.json", "Anh · Championship"),
    "SP1": ("es.1.json", "Tây Ban Nha · La Liga"),
    "SP2": ("es.2.json", "Tây Ban Nha · Segunda"),
    "D1": ("de.1.json", "Đức · Bundesliga"),
    "D2": ("de.2.json", "Đức · Bundesliga 2"),
    "I1": ("it.1.json", "Ý · Serie A"),
    "I2": ("it.2.json", "Ý · Serie B"),
    "F1": ("fr.1.json", "Pháp · Ligue 1"),
    "F2": ("fr.2.json", "Pháp · Ligue 2"),
    "N1": ("nl.1.json", "Hà Lan · Eredivisie"),
    "P1": ("pt.1.json", "Bồ Đào Nha · Liga Portugal"),
    "SC0": ("sco.1.json", "Scotland · Premiership"),
}

_CACHE: Dict[str, Tuple[float, List[Dict[str, Any]]]] = {}


def season_slug(year: int) -> str:
    return f"{year}-{(year + 1) % 100:02d}"


def _team_key(name: str) -> str:
    return normalize_team_name(name).canonical_name or name.strip().lower()


def _parse_kickoff(date_str: str, time_str: Optional[str]) -> Optional[datetime]:
    if not date_str:
        return None
    hhmm = (time_str or "").strip() or "15:00"
    if len(hhmm) == 4 and ":" in hhmm:
        hhmm = "0" + hhmm
    try:
        return datetime.strptime(f"{date_str.strip()} {hhmm}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    except ValueError:
        try:
            return datetime.strptime(date_str.strip(), "%Y-%m-%d").replace(hour=15, tzinfo=timezone.utc)
        except ValueError:
            return None


def parse_openfootball(
    data: Dict[str, Any],
    division: str,
    league_name: str,
    source_url: str,
) -> Tuple[List[Dict[str, Any]], int]:
    """Parse an openfootball/football.json league payload into normalized fixture/result dicts."""
    raw_matches = data.get("matches")
    if not isinstance(raw_matches, list):
        raise ValueError("Sai định dạng JSON openfootball (thiếu danh sách matches)")
    rows: Dict[str, Dict[str, Any]] = {}
    rejected = 0
    for item in raw_matches:
        try:
            if not isinstance(item, dict):
                raise ValueError
            home = str(item.get("team1") or "").strip()
            away = str(item.get("team2") or "").strip()
            if not home or not away or home == away:
                raise ValueError
            dt = _parse_kickoff(str(item.get("date") or ""), item.get("time"))
            if dt is None:
                raise ValueError
            mid = (
                "gh_"
                + division
                + "_"
                + hashlib.sha256(f"{dt.date().isoformat()}|{_team_key(home)}|{_team_key(away)}".encode()).hexdigest()[:24]
            )
            row: Dict[str, Any] = {
                "id": mid,
                "division": division,
                "league": league_name,
                "home": _team_key(home),
                "away": _team_key(away),
                "homeName": home,
                "awayName": away,
                "time": dt,
                "url": source_url,
                "round": item.get("round"),
                "kickoffUnconfirmed": not bool(re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d", str(item.get("time") or "").strip())),
            }
            score = item.get("score")
            if isinstance(score, dict) and isinstance(score.get("ft"), list) and len(score["ft"]) == 2:
                hg, ag = int(score["ft"][0]), int(score["ft"][1])
                if min(hg, ag) < 0 or max(hg, ag) > 40:
                    raise ValueError
                row["hg"] = hg
                row["ag"] = ag
            rows[mid] = row
        except (TypeError, ValueError, KeyError):
            rejected += 1
    return sorted(rows.values(), key=lambda x: x["time"]), rejected


def _download_json(url: str) -> Dict[str, Any]:
    req = Request(
        url,
        headers={
            "User-Agent": "PitchMind/6.2 (openfootball-github)",
            "Accept": "application/json, text/plain, */*",
        },
    )
    with urlopen(req, timeout=12) as resp:
        raw = resp.read(5_000_001)
        if len(raw) > 5_000_000:
            raise ValueError("Tệp JSON vượt giới hạn 5MB")
        return json.loads(raw.decode("utf-8"))


async def _fetch_league_season(
    division: str,
    code: str,
    league_name: str,
    slug: str,
    ttl_sec: int,
    bypass_cache: bool = False,
) -> List[Dict[str, Any]]:
    cache_key = f"{slug}/{code}"
    cached = _CACHE.get(cache_key)
    if not bypass_cache and cached and time.monotonic() - cached[0] < ttl_sec:
        return cached[1]
    raw_url = f"{RAW_BASE}/{slug}/{code}"
    web_url = f"{WEB_BASE}/{slug}/{code}"
    for attempt in range(2):
        try:
            payload = await asyncio.to_thread(_download_json, raw_url)
            rows, _ = parse_openfootball(payload, division, league_name, web_url)
            _CACHE[cache_key] = (time.monotonic(), rows)
            return rows
        except Exception:
            if attempt:
                raise
            await asyncio.sleep(0.4)
    return []


async def fetch_github_football(
    pending: Tuple[str, ...] | set = (),
    days_ahead: int = 7,
    bypass_cache: bool = False,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    """Fetch upcoming fixtures (next `days_ahead` days) and real historical results from GitHub openfootball."""
    now = utcnow()
    year = now.year - (now.month < 7)
    cur_slug = season_slug(year)
    prev_slug = season_slug(year - 1)

    sem = asyncio.Semaphore(5)
    matches: List[Dict[str, Any]] = []
    finished: List[Dict[str, Any]] = []
    warnings: List[str] = []
    ok_leagues = 0

    async def process_league(div: str, code: str, league_name: str) -> None:
        nonlocal ok_leagues
        async with sem:
            try:
                cur_rows = await _fetch_league_season(div, code, league_name, cur_slug, ttl_sec=1800, bypass_cache=bypass_cache)
                ok_leagues += 1
            except Exception as exc:
                warnings.append(f"GitHub {div} ({cur_slug}): {describe(exc)}")
                cur_rows = []

            prev_rows: List[Dict[str, Any]] = []
            try:
                prev_rows = await _fetch_league_season(div, code, league_name, prev_slug, ttl_sec=7200)
            except Exception:
                prev_rows = []

            all_rows = prev_rows + cur_rows
            results = [r for r in all_rows if "hg" in r and "ag" in r]
            upcoming = [
                r
                for r in cur_rows
                if "hg" not in r and now < r["time"] <= now + timedelta(days=days_ahead)
            ]

            for r in results:
                if r["time"] + timedelta(hours=2) < now and (
                    r["id"] in pending or r["time"] >= now - timedelta(days=7)
                ):
                    finished.append(event(r, "GitHub • openfootball", now, "FT"))

            for r in upcoming:
                m = event(r, "GitHub • openfootball", now)
                if r.get("kickoffUnconfirmed"):
                    m.update(kickoffUnconfirmed=True, displayStage="Chờ giờ đá", dateKey=r["time"].date().isoformat())
                add_history(m, results, now)
                matches.append(m)

    await asyncio.gather(
        *(process_league(div, code, name) for div, (code, name) in GITHUB_LEAGUES.items())
    )

    if ok_leagues == 0:
        GITHUB_HEALTH.mark_failure("Không tải được dữ liệu từ GitHub openfootball.")
    elif warnings:
        GITHUB_HEALTH.note(f"Đã tải {ok_leagues}/{len(GITHUB_LEAGUES)} giải từ GitHub.")
    else:
        GITHUB_HEALTH.mark_success()

    if matches:
        try:
            from backend.core.markets import instant
            board = await load_board([instant(m["kickoffUtc"]) for m in matches if instant(m.get("kickoffUtc"))])
            for m in matches:
                attach(m, board)
        except Exception:
            pass

    return sorted(matches, key=lambda m: m["kickoffUtc"]), finished, [] if ok_leagues > 0 else warnings[:2]
