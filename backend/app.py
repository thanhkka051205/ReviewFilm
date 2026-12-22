"""
PitchMind AI Pro V7.1 — FastAPI Modular Monolith Server
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import Body, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from backend.backtesting.engine import run_walk_forward_backtest
from backend.backtesting.replay import collect, replay
from backend.config import CONFIG, FRONTEND_DIR, ROOT_DIR
from backend.core.markets import MIN_LEG, MIN_PROB, MIN_SCORE, MIN_SINGLE, instant
from backend.database.db import (
    backup_database,
    db_session,
    get_setting,
    init_db,
    set_setting,
)
from backend.database.migration import migrate_from_json_if_exists
from backend.database.picks import min_quality, observed_rates, save_single, save_ticket
from backend.models.analysis_v7 import analyze_dashboard
from backend.providers.live_api import LIVE_HEALTH, fetch_live
from backend.providers.openliga import OPENLIGA_HEALTH
from backend.providers.live_public import PUBLIC_LIVE_HEALTH, fetch_public_live
from backend.models.ensemble import analyze_match_v6, build_model_parlays, build_parlay_combinations
from backend.monitoring.logger import LOGGER, clear_ring_logs, get_recent_logs
from backend.providers.api_football import AF_HEALTH, load_lineups
from backend.providers.feeds import utcnow
from backend.providers.flashscore_provider import (
    AISCORE_HEALTH,
    FLASHSCORE_HEALTH,
    aiscore_today,
    browser_pool_status,
    close_browser_pool,
    scrape_match_details_online,
)
from backend.providers.football_csv import CSV_HEALTH
from backend.providers.football_data_provider import FOOTBALL_DATA_HEALTH
from backend.providers.google_news_provider import (
    GOOGLE_NEWS_HEALTH,
    fetch_team_google_intel,
)
from backend.providers.odds_api import ODDS_HEALTH, supplement_named_live
from backend.providers.openfootball_github import GITHUB_HEALTH
from backend.providers.scoreboard import SCOREBOARD_HEALTH
from backend.providers.sync import PRICED, BASE_SOURCES, main_feed, official, unique, web_feed, enrich_recovered_history
from backend.security.auth import verify_lan_access
from backend.settlement.reconciler import reconcile_all_predictions

SYNC_LOCK = asyncio.Lock()
REPLAY_LOCK = asyncio.Lock()
RUNTIME_CACHE: Dict[str, Any] = {
    "matches": [],
    "last_sync": None,
    "start_time": time.time(),
    "last_error": None,
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    CONFIG.performance_mode = get_setting("performance_mode", CONFIG.performance_mode)
    RUNTIME_CACHE.update(matches=[], last_sync=None, last_error=None, base_time=0, feed_warnings=[])
    # Migrate legacy JSON if present in root or backend
    for candidate in (ROOT_DIR / "pitchmind_store.json", ROOT_DIR / "backend" / "pitchmind_store.json"):
        if candidate.exists():
            migrate_from_json_if_exists(candidate)
    LOGGER.info("PitchMind AI Pro V7.1 started.")
    yield
    await close_browser_pool()
    LOGGER.info("PitchMind AI Pro V7.1 shut down cleanly.")


app = FastAPI(title="PitchMind AI Pro V7.1", version="7.1.0", lifespan=lifespan)

cors_origins = ["*"] if CONFIG.lan_mode else CONFIG.allowed_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)


def _get_favorites() -> List[str]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT entity_name FROM favorites WHERE entity_type='TEAM' ORDER BY id ASC"
        ).fetchall()
        return [r["entity_name"] for r in rows]


def _save_matches_to_db(matches: List[Dict[str, Any]]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        for m in matches:
            conn.execute(
                "INSERT INTO matches (id, fingerprint, source, source_url, league, date_key, date_label, day_offset, state, minute, stoppage_minute, display_stage, home_team, away_team, home_score, away_score, data_quality_score, payload_json, fetched_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET fingerprint=excluded.fingerprint, source_url=excluded.source_url, league=excluded.league, date_key=excluded.date_key, date_label=excluded.date_label, day_offset=excluded.day_offset, home_team=excluded.home_team, away_team=excluded.away_team, fetched_at=excluded.fetched_at, state=excluded.state, minute=excluded.minute, stoppage_minute=excluded.stoppage_minute, display_stage=excluded.display_stage, home_score=excluded.home_score, away_score=excluded.away_score, data_quality_score=excluded.data_quality_score, payload_json=excluded.payload_json, updated_at=excluded.updated_at",
                (
                    m["id"],
                    m["fingerprint"],
                    m["source"],
                    m.get("url"),
                    m["league"],
                    m["dateKey"],
                    m.get("dateLabel"),
                    m.get("dayOffset", 0),
                    m["state"],
                    m.get("minute", 0),
                    m.get("stoppageMinute", 0),
                    m.get("displayStage"),
                    m["home"]["name"],
                    m["away"]["name"],
                    m.get("homeScore"),
                    m.get("awayScore"),
                    m.get("ai", {}).get("dataQuality", {}).get("score", 0),
                    json.dumps(m, ensure_ascii=False),
                    m["fetchedAt"],
                    now,
                ),
            )


def _load_cached_matches_from_db() -> List[Dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT payload_json FROM matches ORDER BY updated_at DESC, day_offset ASC LIMIT 600"
        ).fetchall()
        out = []
        for r in rows:
            try:
                out.append(json.loads(r["payload_json"]))
            except Exception:
                pass
        return out


@app.get("/")
def serve_frontend():
    idx = FRONTEND_DIR / "index.html"
    if not idx.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html not found")
    return FileResponse(str(idx))


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "version": "7.1.0",
        "uptimeSec": round(time.time() - RUNTIME_CACHE["start_time"], 1),
        "performanceMode": CONFIG.performance_mode,
        "lastSync": RUNTIME_CACHE["last_sync"],
        "cachedMatches": len(RUNTIME_CACHE["matches"]),
    }


@app.get("/api/providers/status")
def providers_status():
    return {
        "providers": [
            CSV_HEALTH.to_dict(),
            SCOREBOARD_HEALTH.to_dict(),
            AF_HEALTH.to_dict(),
            LIVE_HEALTH.to_dict(),
            OPENLIGA_HEALTH.to_dict(),
            PUBLIC_LIVE_HEALTH.to_dict(),
            ODDS_HEALTH.to_dict(),
            FLASHSCORE_HEALTH.to_dict(),
            AISCORE_HEALTH.to_dict(),
            GOOGLE_NEWS_HEALTH.to_dict(),
            GITHUB_HEALTH.to_dict(),
            FOOTBALL_DATA_HEALTH.to_dict(),
        ]
    }


@app.get("/api/system/status", dependencies=[Depends(verify_lan_access)])
def system_status():
    db_size_kb = round(CONFIG.db_path.stat().st_size / 1024.0, 1) if CONFIG.db_path.exists() else 0.0
    return {
        "version": "7.1.0",
        "performanceMode": CONFIG.performance_mode,
        "profile": CONFIG.profile(),
        "timezone": CONFIG.timezone,
        "lanMode": CONFIG.lan_mode,
        "database": {"path": str(CONFIG.db_path.name), "sizeKB": db_size_kb, "walMode": True},
        "browserPool": browser_pool_status(),
        "lastSync": RUNTIME_CACHE["last_sync"],
        "lastError": RUNTIME_CACHE["last_error"],
        "providers": providers_status()["providers"],
    }


def _enrich(matches):
    favs = _get_favorites()
    favset = {f.casefold() for f in favs}
    threshold = min_quality()
    now = utcnow()
    out = []
    with db_session() as conn:
        intel = {r["team_key"]: r for r in conn.execute("SELECT * FROM team_intel")}
    for raw in matches:
        m = {k: v for k, v in raw.items() if k not in ("ai", "preMatchLock", "isFavorite")}
        for side in ("home", "away"):
            m[side] = dict(m[side])
            row = intel.get(m[side]["name"].lower())
            if row:
                m[side].update(
                    intelHeadlines=json.loads(row["headlines_json"] or "[]"), intelUpdatedAt=row["updated_at"]
                )
        kickoff = instant(m.get("kickoffUtc"))
        if kickoff and not m.get("kickoffUnconfirmed") and kickoff <= now and m["state"] in ("SCHEDULED", "LINEUPS_AVAILABLE"):
            m.update(state="UNKNOWN", displayStage="Chờ trạng thái")
        if m.get("kickoffUnconfirmed"):
            m["kickoffUtc"] = None
        m["ai"] = analyze_match_v6(m, threshold, now=now)
        m["analysisV7"] = analyze_dashboard(m, m["ai"], now=now)
        m["isFavorite"] = any(m[s]["name"].casefold() in favset for s in ("home", "away"))
        out.append(m)
    out.sort(
        key=lambda m: (
            not m["ai"]["canPredict"],
            not m["ai"]["parlayPick"],
            not m["isFavorite"],
            not m["isLive"],
            m.get("dayOffset", 0),
            -m["ai"]["dataQuality"]["score"],
            m["id"],
        )
    )
    return out, favs


async def _refresh(live_only, selected_id, limit):
    old = RUNTIME_CACHE["matches"]
    base = [m for m in old if m["source"] in BASE_SOURCES and not m.get("isLive")]
    other = [m for m in old if m["source"] not in BASE_SOURCES and not m.get("syncFailed") and not m.get("isLive")]
    warnings = list(RUNTIME_CACHE.get("feed_warnings", []))
    settled = []
    due = (
        (not live_only and not RUNTIME_CACHE.get("aiscore_requested"))
        or not RUNTIME_CACHE.get("base_time")
        or time.time() - RUNTIME_CACHE.get("base_time", 0) >= 600
    )
    if due:
        try:
            fresh, settled, warnings = await main_feed()
            if not fresh and not warnings:
                warnings = ["Chưa có lịch sắp đá từ nguồn odds."]
            # Drop previous publications whenever a complete refresh has no fixtures.
            base = fresh
            if fresh or settled:
                RUNTIME_CACHE["last_sync"] = utcnow().isoformat()
        except Exception as exc:
            warnings = [f"Đồng bộ nguồn odds lỗi {type(exc).__name__}. Dữ liệu lưu tạm đã bị khóa."]
            base = [dict(m, syncFailed=True) for m in base]
            LOGGER.exception("Primary sync failed")
        RUNTIME_CACHE["base_time"] = time.time()
        RUNTIME_CACHE["feed_warnings"] = list(warnings)
        org = await official()
        if CONFIG.football_data_api_key:
            other = [m for m in other if m["source"] != "football-data.org"] + org
    api_live = []
    if CONFIG.api_football_key:
        api_live, live_warnings = await fetch_live(selected_id)
        warnings.extend(live_warnings)
    # Independent fallback when API authentication/quota fails. Keep it available
    # even with a configured but unusable key. Avoid extra network on non-live
    # ordinary list refresh if the API is not configured.
    if not CONFIG.api_football_key and due:
        api_live = [m for m in base if m.get("isLive") and m.get("source") == "ESPN"]
    if not api_live and ((live_only and not due) or (due and CONFIG.api_football_key)):
        api_live, fallback_warnings = await fetch_public_live()
        warnings.extend(fallback_warnings)
    selected_live = next((m for m in api_live if m["id"] == selected_id and m["state"] in ("HALF_TIME", "SECOND_HALF")), None)
    if selected_live:
        selected_live.setdefault("liveQuotes", []).extend(await supplement_named_live(selected_live))
    # A manual AiScore request must not depend on failure at another provider.
    if RUNTIME_CACHE.get("aiscore_requested"):
        direct = await aiscore_today(limit)
        if direct:
            other = [m for m in other if m.get("source") != "AiScore.com"] + direct
            RUNTIME_CACHE["web_time"] = utcnow().isoformat()
            RUNTIME_CACHE["ai_note"] = f"AiScore đã đọc {len(direct)} trận trước khi loại trùng."
        else:
            RUNTIME_CACHE["ai_note"] = AISCORE_HEALTH.last_error or "Chưa đọc được AiScore."
            warnings.append(RUNTIME_CACHE["ai_note"])
    # Full browser schedule is available manually or when the keyless feed is empty.
    elif (live_only and not api_live) or not base or RUNTIME_CACHE.get("web_requested"):
        browser = await web_feed(limit, live_only)
        if browser:
            by_id = {
                m["id"]: m
                for m in other
                if (live_only and not m.get("isLive")) or m["source"] == "football-data.org"
            }
            by_id.update({m["id"]: m for m in browser})
            other = list(by_id.values())
            RUNTIME_CACHE["web_time"] = utcnow().isoformat()
        else:
            other = [m for m in other if not m.get("isLive")]
            warnings.append("Chưa lấy được lịch web hoặc không có trận live.")
    if selected_id:
        sel = next(
            (
                m
                for m in other
                if m["id"] == selected_id and m.get("isLive") and m["source"] == "Flashscore.vn"
            ),
            None,
        )
        if sel:
            try:
                detail = await scrape_match_details_online(selected_id, include_h2h=False)
                sel["liveStats"] = dict(detail["liveStats"], observedAt=utcnow().isoformat())
            except Exception:
                warnings.append("Chưa lấy được thống kê trực tiếp.")
    if settled:
        _save_matches_to_db(settled)
        reconcile_all_predictions(settled)
    if other:
        reconcile_all_predictions(other)
    now = utcnow()
    base = [
        m
        for m in base
        if m["state"] != "FINISHED" and (not instant(m.get("kickoffUtc")) or instant(m["kickoffUtc"]) > now)
    ]
    # Restore only a previously observed kickoff from the same native match ID
    # for live web rows; never infer kickoff from a live minute.
    old_by_id={m['id']:m for m in old}
    for m in other:
        previous=old_by_id.get(m['id'],{})
        ko=instant(previous.get('kickoffUtc'))
        if m.get('isLive') and not m.get('kickoffUtc') and ko and not previous.get('kickoffUnconfirmed') and previous.get('dateKey')==m.get('dateKey') and all(previous.get(s,{}).get('name')==m[s]['name'] for s in ('home','away')) and 0<=(now-ko).total_seconds()<=4*3600:
            m['kickoffUtc']=ko.isoformat()
            m['kickoffSource']='previously-observed-same-id'
    RUNTIME_CACHE["matches"] = enrich_recovered_history(list(unique(api_live + base + other + settled)))
    RUNTIME_CACHE["last_error"] = " ".join(warnings) or None


@app.get("/api/matches", dependencies=[Depends(verify_lan_access)])
async def get_matches(
    refresh: bool = False,
    live_only: bool = False,
    selected_id: Optional[str] = None,
    limit: int = Query(default=600, ge=1, le=600),
    web: bool = False,
    aiscore: bool = False,
):
    async with SYNC_LOCK:
        if not RUNTIME_CACHE["matches"] and not RUNTIME_CACHE.get("base_time"):
            RUNTIME_CACHE["matches"] = [dict(m, syncFailed=True) for m in _load_cached_matches_from_db()]
        sync = refresh or web or aiscore or not RUNTIME_CACHE.get("base_time")
        if sync:
            RUNTIME_CACHE["aiscore_requested"] = aiscore
            RUNTIME_CACHE["web_requested"] = web
            await _refresh(live_only, selected_id, 600)
        enriched, favs = _enrich(RUNTIME_CACHE["matches"])
        if sync:
            _save_matches_to_db(enriched)
        with db_session() as conn:
            for m in enriched:
                if m["ai"]["canPredict"]:
                    save_single(conn, m, auto=True)
            locks = {
                r["match_id"]: dict(r)
                for r in conn.execute(
                    "SELECT * FROM predictions WHERE prediction_kind='PRE_MATCH_LOCK' ORDER BY created_at"
                )
            }
        for m in enriched:
            lk=locks.get(m["id"])
            # Old imported entries stay in History, not in current analysis.
            m["preMatchLock"] = lk if lk and lk.get('model_version')!='4.x-migrated' and lk.get('source') and lk.get('data_quality_score',0)>=MIN_SCORE else None
        shown = enriched[:limit]
        priced = [m for m in shown if m["ai"]["dataQuality"]["marketCount"]]
        targets = [m for m in shown if m["state"] in ("SCHEDULED", "LINEUPS_AVAILABLE") and not m.get("isLive")]
        coverage = {
            "priced": len(priced),
            "target": len(targets),
            "singleReady": sum(bool(m["ai"]["primaryPick"]) for m in shown),
            "sources": sorted({m["ai"]["marketOdds"]["source"] for m in priced if m["ai"].get("marketOdds")}),
            "modelReady": sum(m['analysisV7']['status']=='READY' for m in shown),
            "missingHistory": sum(m['analysisV7']['phase']!='CLOSED' and not m['ai']['dataQuality']['hasHistory'] for m in shown),
            "targetBookMatches": sum(any(m['analysisV7']['targetBooks'].values()) for m in shown),
            "liveCount": sum(bool(m.get('isLive')) for m in shown),
            "scheduleConflicts": sum(bool(m.get('scheduleConflict')) for m in shown),
        }
        return {
            "matches": shown,
            "priceCoverage": coverage,
            "aiNote": RUNTIME_CACHE.get("ai_note") if aiscore else None,
            "count": len(shown),
            "total": len(enriched),
            "lastSync": RUNTIME_CACHE["last_sync"],
            "lastError": RUNTIME_CACHE["last_error"],
            "lastWebSync": RUNTIME_CACHE.get("web_time"),
            "favorites": favs,
            "parlays": build_parlay_combinations(shown),
            "modelParlays": build_model_parlays(shown),
            "filters": get_app_settings(),
        }


@app.post("/api/matches/{match_id}/analyze", dependencies=[Depends(verify_lan_access)])
@app.post("/api/matches/{match_id}/deep-analyze", dependencies=[Depends(verify_lan_access)])
async def deep_analyze_match(match_id: str):
    m = next((x for x in RUNTIME_CACHE["matches"] if x["id"] == match_id), None)
    if not m:
        raise HTTPException(404, "Không tìm thấy trận đấu.")
    if m["source"] == "Flashscore.vn":
        try:
            det = await scrape_match_details_online(match_id, include_h2h=True)
            m["liveStats"] = dict(det["liveStats"], observedAt=utcnow().isoformat())
            for side in ("home", "away"):
                m[side].update(formation=det[side + "_formation"], form=det[side + "_form"])
            if det.get("h2h_summary"):
                m["h2h"].update(summary=det["h2h_summary"], avgGoals=det["h2h_avg_goals"], status="OBSERVED")
            if det.get("quotes"):
                m["quotes"] = det["quotes"] + (m.get("quotes") or [])
            m["deepSynced"] = bool(
                det.get("h2h_summary") or det["liveStats"]["synced"] or det.get("home_form") or det.get("quotes")
            )
        except Exception:
            m["deepSynced"] = False
    elif m["source"] == "API-Football" and CONFIG.api_football_key:
        try:
            m["deepSynced"] = await load_lineups(m)
        except Exception:
            m["deepSynced"] = False
    intel = await google_intel(TeamIntelPayload(home_team=m["home"]["name"], away_team=m["away"]["name"]))
    current = _enrich([m])[0][0]
    _save_matches_to_db([current])
    return {"match": current, "ai": current["ai"], "teamIntel": intel}


class TeamIntelPayload(BaseModel):
    home_team: str
    away_team: Optional[str] = None


@app.post("/api/teams/google-intel", dependencies=[Depends(verify_lan_access)])
async def google_intel(body: TeamIntelPayload):
    if body.away_team:
        res_h, res_a = await asyncio.gather(
            fetch_team_google_intel(body.home_team), fetch_team_google_intel(body.away_team)
        )
    else:
        res_h, res_a = await fetch_team_google_intel(body.home_team), None
    now = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        for t in [x for x in (res_h, res_a) if x]:
            conn.execute(
                "INSERT INTO team_intel (team_key, team_name, summary, injuries_json, headlines_json, xg_multiplier, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(team_key) DO UPDATE SET summary=excluded.summary, injuries_json=excluded.injuries_json, headlines_json=excluded.headlines_json, xg_multiplier=excluded.xg_multiplier, updated_at=excluded.updated_at",
                (
                    t["team"].lower(),
                    t["team"],
                    t["summary"],
                    json.dumps(t["injuries"], ensure_ascii=False),
                    json.dumps(t["headlines"], ensure_ascii=False),
                    t["xgMultiplier"],
                    now,
                ),
            )
    return {"home": res_h, "away": res_a}


@app.post("/api/matches/{match_id}/sniper-pick", dependencies=[Depends(verify_lan_access)])
async def save_sniper_pick(match_id: str, expected: Optional[dict] = Body(default=None)):
    async with SYNC_LOCK:
        m = next((m for m in RUNTIME_CACHE["matches"] if m["id"] == match_id), None)
        if not m:
            raise HTTPException(404, "Không tìm thấy trận đấu.")
        current = _enrich([m])[0][0]
        pk = current["ai"]["primaryPick"] if current["ai"].get("marketOdds") else (current["ai"]["primaryPick"] or current["ai"].get("modelPick"))
        if not pk:
            raise HTTPException(422, current["ai"]["reason"])
        if expected is not None and expected != pk:
            raise HTTPException(409, "Giá hoặc dự báo đã thay đổi. Vui lòng làm mới.")
        with db_session() as conn:
            pid = save_single(conn, current, auto=False)
        if not pid:
            raise HTTPException(422, "Đã qua giờ bóng lăn.")
        return {"status": "ok", "id": pid, "sniper": pk}


class ParlaySavePayload(BaseModel):
    legs: List[Dict[str, Any]] = Field(min_length=2, max_length=10)
    bookmaker: str
    totalMarketOdds: Optional[float] = None
    independentProb: float


@app.post("/api/history/save-parlay", dependencies=[Depends(verify_lan_access)])
async def save_parlay(body: ParlaySavePayload):
    async with SYNC_LOCK:
        ids = {leg.get("matchId") for leg in body.legs if isinstance(leg.get("matchId"), str)}
        if len(ids) != len(body.legs):
            raise HTTPException(422, "Mã trận trùng hoặc không hợp lệ.")
        selected = [m for m in RUNTIME_CACHE["matches"] if m["id"] in ids]
        matches, _ = _enrich(selected)
        candidate = next(
            (
                p
                for p in (build_parlay_combinations(matches) + build_model_parlays(matches))
                if p["size"] == len(ids)
                and p["bookmaker"] == body.bookmaker
                and p["legs"] == body.legs
                and p["totalMarketOdds"] == body.totalMarketOdds
                and abs(p["independentProb"] - body.independentProb) < 1e-9
            ),
            None,
        )
        if not candidate:
            raise HTTPException(422, "Vé không còn đủ chuẩn hoặc dữ liệu đã thay đổi. Hãy làm mới.")
        pid = save_ticket(candidate)
        if not pid:
            raise HTTPException(422, "Có trận đã bắt đầu.")
        return {"status": "ok", "id": pid}


class FavPayload(BaseModel):
    team: str


@app.post("/api/favorites/toggle", dependencies=[Depends(verify_lan_access)])
def toggle_favorite(body: FavPayload):
    t = body.team.strip()
    now = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        row = conn.execute(
            "SELECT id FROM favorites WHERE entity_type='TEAM' AND LOWER(entity_name)=LOWER(?)", (t,)
        ).fetchone()
        if row:
            conn.execute("DELETE FROM favorites WHERE id=?", (row["id"],))
            action = "removed"
        else:
            conn.execute(
                "INSERT INTO favorites (entity_type, entity_name, created_at) VALUES ('TEAM', ?, ?)", (t, now)
            )
            action = "added"
    return {"action": action, "favorites": _get_favorites()}


class FavBatchPayload(BaseModel):
    teams: List[str]


@app.post("/api/favorites/batch", dependencies=[Depends(verify_lan_access)])
def batch_favorites(body: FavBatchPayload):
    now = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        for t in body.teams:
            tc = t.strip()
            if tc:
                conn.execute(
                    "INSERT OR IGNORE INTO favorites (entity_type, entity_name, created_at) VALUES ('TEAM', ?, ?)",
                    (tc, now),
                )
    return {"favorites": _get_favorites()}


@app.get("/api/predictions/history", dependencies=[Depends(verify_lan_access)])
def _db_finished_matches(limit: int = 300) -> List[Dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT payload_json FROM matches WHERE state='FINISHED' ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out = []
    for r in rows:
        try:
            out.append(json.loads(r["payload_json"]))
        except Exception:
            pass
    return out


@app.post("/api/history/reconcile", dependencies=[Depends(verify_lan_access)])
async def reconcile_history_now():
    from backend.providers.openfootball_github import fetch_github_football
    from backend.providers.football_csv import fetch_csv
    from backend.providers.sync import pending_ids

    pending = pending_ids()
    finished: List[Dict[str, Any]] = []
    try:
        _, gh_ft, _ = await fetch_github_football(pending, bypass_cache=True)
        finished.extend(gh_ft)
    except Exception:
        pass
    try:
        _, csv_ft, _ = await fetch_csv(pending)
        finished.extend(csv_ft)
    except Exception:
        pass
    if finished:
        _save_matches_to_db(finished)
    pool = finished + list(RUNTIME_CACHE["matches"]) + _db_finished_matches()
    count = reconcile_all_predictions(pool, allow_pair_fallback=True) if pool else 0
    data = get_history()
    data["reconciled"] = count
    return data


@app.get("/api/history", dependencies=[Depends(verify_lan_access)])
def get_history():
    pool = list(RUNTIME_CACHE["matches"]) + _db_finished_matches()
    if pool:
        reconcile_all_predictions(pool)
    with db_session() as conn:
        rates = observed_rates(conn)
        rows = conn.execute("SELECT * FROM predictions ORDER BY created_at DESC").fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["legs"] = json.loads(d["legs_json"]) if d.get("legs_json") else None
            items.append(d)

    locks = [x for x in items if x["prediction_kind"] == "PRE_MATCH_LOCK"]
    other = [x for x in items if x["prediction_kind"] != "PRE_MATCH_LOCK"]
    return {
        "history": other,
        "preMatchLocks": locks,
        "rates": rates,
        "winRate": rates["singles"]["winRate"],
        "won": rates["singles"]["won"],
        "settled": rates["singles"]["n"],
    }


@app.get("/api/history/export-txt", dependencies=[Depends(verify_lan_access)])
def export_txt():
    data = get_history()
    lines = [
        "======================================================================",
        "        PITCHMIND AI PRO V6.1 - LỊCH SỬ DỰ ĐOÁN",
        f"        Đơn V6 tự đối chiếu {data['won']}/{data['settled']} | Xiên {data['rates']['parlays']['won']}/{data['rates']['parlays']['n']}",
        "======================================================================",
        "",
    ]
    for i, h in enumerate(data["history"] + data["preMatchLocks"], 1):
        lines.append(
            f"{i:02d}. [{h['created_at'][:16]}] {h['match_name']} | {h['prediction_kind']} ({h['market_type']}): "
            f"{h['selection']} ({h['model_prob']}% @ {h['market_odds']}, Fair {h['fair_odds']}, {h['source']}) | KQ: {h['actual_result']} | {h['status']}"
        )
    return PlainTextResponse("\n".join(lines) + "\n")


@app.get("/api/history/export-csv", dependencies=[Depends(verify_lan_access)])
def export_csv():
    data = get_history()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ID",
            "Match",
            "Kind",
            "Market",
            "Selection",
            "Prob%",
            "FairOdds",
            "MarketOdds",
            "Source",
            "Legs",
            "Quality",
            "ModelVersion",
            "Actual",
            "Status",
            "CreatedAt",
        ]
    )
    for h in data["history"] + data["preMatchLocks"]:
        writer.writerow(
            [
                h["id"],
                h["match_name"],
                h["prediction_kind"],
                h["market_type"],
                h["selection"],
                h["model_prob"],
                h["fair_odds"],
                h["market_odds"],
                h["source"],
                h["legs_json"],
                h["data_quality_score"],
                h["model_version"],
                h["actual_result"],
                h["status"],
                h["created_at"],
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=pitchmind_history.csv"},
    )


class SettlePayload(BaseModel):
    status: str = Field(pattern="^(WON|LOST|VOID)$")
    actual: str = ""


@app.post("/api/history/{entry_id}/settle", dependencies=[Depends(verify_lan_access)])
def manual_settle(entry_id: str, body: SettlePayload):
    now = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        row = conn.execute("SELECT status FROM predictions WHERE id=?", (entry_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy dự đoán.")
        conn.execute(
            "UPDATE predictions SET status=?, actual_result=COALESCE(NULLIF(?, ''), actual_result), settled_at=? WHERE id=?",
            (body.status, body.actual, now, entry_id),
        )
        conn.execute(
            "INSERT INTO audit_logs (action, entity_id, detail, created_at) VALUES (?, ?, ?, ?)",
            ("MANUAL_SETTLE", entry_id, f"{row['status']} -> {body.status} ({body.actual})", now),
        )
    return {"status": "ok"}


@app.get("/api/models", dependencies=[Depends(verify_lan_access)])
def list_models():
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM model_versions ORDER BY trained_at DESC").fetchall()
        return {"models": [dict(r) for r in rows]}


@app.get("/api/backtest/run", dependencies=[Depends(verify_lan_access)])
def run_backtest_from_db():
    with db_session() as conn:
        rows = conn.execute(
            "SELECT home_team, away_team, home_score, away_score, league FROM matches "
            "WHERE state='FINISHED' AND home_score IS NOT NULL AND away_score IS NOT NULL ORDER BY date_key ASC"
        ).fetchall()
    samples = [
        {
            "home": r["home_team"],
            "away": r["away_team"],
            "homeGoals": r["home_score"],
            "awayGoals": r["away_score"],
            "league": r["league"],
        }
        for r in rows
    ]
    return run_walk_forward_backtest(samples)


@app.post("/api/backtest/v6", dependencies=[Depends(verify_lan_access)])
async def backtest_v6():
    if REPLAY_LOCK.locked():
        raise HTTPException(409, "Đang có một lần kiểm định khác.")
    async with REPLAY_LOCK:
        try:
            archive = await collect()
        except Exception:
            raise HTTPException(502, "Thiếu tệp lịch sử. Chưa tính tỷ lệ từ dữ liệu không đầy đủ.")
        return await asyncio.to_thread(replay, archive, min_quality())


@app.get("/api/backtest/report", dependencies=[Depends(verify_lan_access)])
def backtest_report():
    report_path = ROOT_DIR / "docs" / "KIEM_DINH_V6.json"
    if not report_path.exists():
        raise HTTPException(404, "Chưa có báo cáo kiểm định.")
    return FileResponse(report_path, media_type="application/json")


class SettingsPayload(BaseModel):
    performance_mode: Optional[str] = Field(default=None, pattern="^(ECO|BALANCED|PERFORMANCE)$")
    min_quality: Optional[int] = Field(default=None, ge=MIN_SCORE, le=100)


@app.get("/api/settings", dependencies=[Depends(verify_lan_access)])
def get_app_settings():
    return {
        "performanceMode": CONFIG.performance_mode,
        "minQuality": min_quality(),
        "minSingleOdds": MIN_SINGLE,
        "minLegOdds": MIN_LEG,
        "minProbability": MIN_PROB,
        "csvMaxHours": CONFIG.csv_max_hours,
        "apiMaxHours": CONFIG.api_max_hours,
        "apiFootball": bool(CONFIG.api_football_key),
        "apiFootballStatus": AF_HEALTH.status,
        "apiFootballError": AF_HEALTH.last_error,
        "oddsApi": bool(CONFIG.odds_key),
        "oddsApiStatus": ODDS_HEALTH.status,
        "oddsApiError": ODDS_HEALTH.last_error,
        "oddsDaily": CONFIG.odds_daily,
        "apiFootballDaily": CONFIG.af_daily,
        "livePollSeconds": CONFIG.live_poll_seconds,
        "timezone": CONFIG.timezone,
        "lanMode": CONFIG.lan_mode,
    }


@app.patch("/api/settings", dependencies=[Depends(verify_lan_access)])
async def update_app_settings(body: SettingsPayload):
    if body.performance_mode:
        CONFIG.performance_mode = body.performance_mode
        set_setting("performance_mode", body.performance_mode)
    if body.min_quality is not None:
        set_setting("min_quality", str(body.min_quality))
    return get_app_settings()


@app.post("/api/backup", dependencies=[Depends(verify_lan_access)])
def create_backup():
    dst = backup_database()
    return {"status": "ok", "backupFile": dst.name}


@app.get("/api/logs", dependencies=[Depends(verify_lan_access)])
def get_logs():
    return {"logs": get_recent_logs(150)}


@app.delete("/api/logs", dependencies=[Depends(verify_lan_access)])
def delete_logs():
    clear_ring_logs()
    return {"status": "cleared"}
