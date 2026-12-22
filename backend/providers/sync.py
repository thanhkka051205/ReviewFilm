"""Feed orchestration. Browser results never inherit another provider's prices."""

import asyncio
import json

from backend.config import CONFIG
from backend.core.recovery import reconcile_fixtures, recover_history
from backend.core.markets import inspect_odds, instant
from backend.database.db import db_session
from backend.providers.api_football import AF_HEALTH, fetch_api
from backend.providers.feeds import event, utcnow
from backend.providers.flashscore_provider import (
    FLASHSCORE_HEALTH,
    scrape_matches_online,
)
from backend.providers.football_csv import fetch_csv
from backend.providers.football_data_provider import fetch_official_matches
from backend.providers.issues import describe
from backend.providers.odds_api import supplement, div_of
from backend.providers.openfootball_github import fetch_github_football
from backend.providers.openliga import fetch_openliga
from backend.providers.live_public import fetch_public_live

PRICED = ("Football-Data.co.uk", "API-Football", "ESPN")
BASE_SOURCES = PRICED + ("GitHub • openfootball", "OpenLigaDB")


def pending_ids():
    ids = set()
    with db_session() as conn:
        for row in conn.execute(
            "SELECT match_id, legs_json FROM predictions WHERE status in ('PENDING','UNVERIFIED')"
        ):
            if row["match_id"]:
                ids.add(row["match_id"])
            for leg in json.loads(row["legs_json"] or "[]"):
                if leg.get("matchId"):
                    ids.add(leg["matchId"])
    return ids


async def main_feed():
    pending = pending_ids()
    api, settled, errors = [], [], []
    if CONFIG.api_football_key:
        try:
            api, settled, errors = await fetch_api(pending)
        except Exception as exc:
            AF_HEALTH.mark_failure(describe(exc))
            errors = ["API-Football · " + describe(exc)]
    active = any(inspect_odds(m, utcnow())[0] for m in api)
    csv = []
    if not active or any(i.startswith("uk_") for i in pending):
        try:
            csv, ft, warnings = await fetch_csv(pending)
            settled += ft
            errors += warnings
        except Exception as exc:
            errors.append("CSV · " + describe(exc))
    gh_matches, gh_ft, gh_warnings = [], [], []
    try:
        gh_matches, gh_ft, gh_warnings = await fetch_github_football(pending)
        settled += gh_ft
        errors += gh_warnings
    except Exception as exc:
        errors.append("GitHub · " + describe(exc))
    base_matches = list(api) + list(csv)
    matches = list(unique(list(base_matches) + list(gh_matches)))
    if not any(m.get("division") in (78, "D1", "OL_BL1") for m in matches) or any(i.startswith("ol_") for i in pending):
        fallback, ft, warn = await fetch_openliga(pending)
        matches = list(unique(matches + fallback))
        settled += ft
        errors += warn
    errors += await supplement(matches)
    if not CONFIG.api_football_key:
        live, warn = await fetch_public_live()
        matches = list(unique(live + matches))
        errors += warn
    return matches, settled, list(dict.fromkeys(errors))


async def official():
    out = []
    if CONFIG.football_data_api_key:
        for raw in await fetch_official_matches():
            try:
                dt = instant(raw["utcDate"])
                if dt is None:
                    continue
                h, a = raw["homeTeam"], raw["awayTeam"]
                row = dict(
                    id=f"org_{raw['id']}",
                    league=raw["competition"]["name"],
                    division=raw["competition"]["id"],
                    time=dt,
                    homeName=h["name"],
                    awayName=a["name"],
                    home=h["id"],
                    away=a["id"],
                )
                if not row["homeName"] or not row["awayName"]:
                    continue
                status = raw["status"]
                if status == "FINISHED" and raw["score"]["duration"] == "REGULAR":
                    row.update(hg=raw["score"]["fullTime"]["home"], ag=raw["score"]["fullTime"]["away"])
                    out.append(event(row, "football-data.org", utcnow(), "FT"))
                elif status in ("TIMED", "SCHEDULED"):
                    out.append(event(row, "football-data.org", utcnow()))
            except (KeyError, ValueError, TypeError):
                continue
    return out


async def web_feed(limit, live):
    try:
        return await asyncio.wait_for(
            scrape_matches_online(limit=limit, live_only_fast=live, days_ahead=7), timeout=35 if live else 70
        )
    except Exception as exc:
        FLASHSCORE_HEALTH.mark_failure(f"Không lấy được lịch web ({type(exc).__name__}).")
        return []


def unique(rows):
    return iter(reconcile_fixtures(rows, utcnow()))


def enrich_recovered_history(matches):
    """Use already downloaded results; no extra per-match API requests."""
    from backend.providers import openfootball_github as gh, football_csv as csv, api_football as af, openliga as ol
    from backend.core.recovery import AF, division
    from collections import defaultdict
    groups = [
        ('GitHub • openfootball', [r for _,rows in gh._CACHE.values() for r in rows]),
        ('Football-Data.co.uk', [r for _,data in csv._cache.values() for r in data[0] if 'hg' in r]),
        ('API-Football', [dict(r,division=AF.get(r['division'])) for rows in af.SEASON_HISTORY.values() for r in rows]),
        ('OpenLigaDB', [dict(r,division='D1') for _,rows,_ in ol._cache.values() for r in rows]),
    ]
    by_div=defaultdict(list)
    for label, rows in groups:
        indexed=defaultdict(list)
        for r in rows:
            if 'hg' in r and 'ag' in r: indexed[r['division']].append(r)
        for div, subset in indexed.items(): by_div[div].append((label, subset))
    now=utcnow()
    for m in matches:
        if m.get('state') not in ('SCHEDULED','LINEUPS_AVAILABLE','FIRST_HALF','FIRST_HALF_STOPPAGE','HALF_TIME','SECOND_HALF'): continue
        # No per-match network calls; only in-memory, validated completed rows.
        recover_history(m,by_div.get(division(m),[]),now)
    return matches
