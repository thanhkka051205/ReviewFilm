"""API-Football v3. Fixture IDs, seasons and kickoff must agree before using odds."""

import asyncio
import re
import time
from datetime import timedelta

import httpx

from backend.config import CONFIG
from backend.core.history import add_history
from backend.core.markets import instant, market
from backend.database.db import db_session
from backend.providers.base import ProviderHealth
from backend.providers.feeds import event, utcnow
from backend.providers.issues import FeedError, describe, provider_error

AF_HEALTH = ProviderHealth(
    "api_football",
    "API-Football v3",
    ["fixtures", "FT", "1X2", "OU_GOALS", "BTTS", "lineups"],
    status="READY" if CONFIG.api_football_key else "UNCONFIGURED",
)
BASE = "https://v3.football.api-sports.io/"
_cache = {}
_pause = 0
_pause_reason = ""
_blocked = {}
SEASON_HISTORY = {}


def reserve_af_call(now):
    name='af_calls_'+now.date().isoformat()
    with db_session() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY,value TEXT NOT NULL,updated_at TEXT NOT NULL)')
        conn.execute('BEGIN IMMEDIATE')
        row=conn.execute('SELECT value FROM settings WHERE key=?',(name,)).fetchone()
        count=int(row['value']) if row else 0
        if count>=CONFIG.af_daily: return False
        conn.execute('INSERT OR REPLACE INTO settings(key,value,updated_at) VALUES(?,?,?)',(name,str(count+1),now.isoformat()))
    return True


async def request(client, endpoint, params, ttl):
    global _pause, _pause_reason
    key = (endpoint, tuple(sorted(params.items())))
    old = _cache.get(key)
    if old and time.monotonic() - old[0] < ttl:
        return old[1]
    if time.monotonic() < _pause:
        raise FeedError(_pause_reason or "Đang chờ kết nối lại API.")
    for attempt in range(2):
        try:
            if not reserve_af_call(utcnow()):
                raise FeedError("Đã dùng hết ngân sách API-Football cục bộ trong ngày UTC.")
            resp = await client.get(
                BASE + endpoint, params=params, headers={"x-apisports-key": CONFIG.api_football_key}
            )
            if resp.status_code in (401, 403):
                _pause = time.monotonic() + 900
                _pause_reason = "API-Football: xác thực thất bại (HTTP 401/403). Kiểm tra API_FOOTBALL_KEY."
            if resp.status_code == 429:
                _pause = time.monotonic() + 65
                _pause_reason = "HTTP 429 · Hết hạn mức API."
                raise FeedError(_pause_reason)
            if resp.status_code >= 500 and not attempt:
                await asyncio.sleep(0.6)
                continue
            resp.raise_for_status()
            data = resp.json()
            if data.get("errors") or not isinstance(data.get("response"), list):
                msg = provider_error(data.get("errors"))
                if "hạn mức" in msg or "Khóa" in msg:
                    _pause = time.monotonic() + 900
                    _pause_reason = msg
                raise FeedError(msg)
            data["_pitchmindObservedAt"] = utcnow().isoformat()
            _cache[key] = (time.monotonic(), data)
            return data
        except httpx.TransportError:
            if attempt:
                raise
            await asyncio.sleep(0.6)


async def all_pages(client, params):
    rows = []
    page = 1
    while True:
        data = await request(client, "odds", {**params, "page": page}, 3600)
        paging = data["paging"]
        if int(paging["current"]) != page:
            raise ValueError("Sai số trang odds.")
        rows.extend(data["response"])
        total = int(paging["total"])
        if page >= total:
            return rows
        if total > 100 or not data["response"]:
            raise ValueError("Phân trang chưa đầy đủ.")
        page += 1


def parse_fixture(item, league, year):
    f, l, t = item["fixture"], item["league"], item["teams"]
    dt = instant(f["date"])
    if not dt or l["id"] != league or l["season"] != year or not f["id"] or not l.get("name"):
        raise ValueError
    if f.get("timestamp") and abs(f["timestamp"] - dt.timestamp()) > 1:
        raise ValueError
    h, a = t["home"], t["away"]
    if not h["id"] or not a["id"] or h["id"] == a["id"] or not h["name"] or not a["name"]:
        raise ValueError
    state = f["status"]["short"]
    row = dict(
        id=f"af_{f['id']}",
        time=dt,
        division=league,
        season=year,
        league=f"{l.get('country', '')} · {l['name']}",
        home=h["id"],
        away=a["id"],
        homeName=h["name"],
        awayName=a["name"],
        state=state,
    )
    if state in ("FT", "AET", "PEN"):
        # Standard 90-minute settlement, including stoppage time, excluding extra time.
        score = item["score"]["fulltime"]
        if not all(type(score[x]) is int and 0 <= score[x] <= 40 for x in ("home", "away")):
            raise ValueError
        row.update(hg=score["home"], ag=score["away"])
    return row


def parse_quotes(obj, row):
    f, l = obj["fixture"], obj["league"]
    stamp = obj.get("update")
    if (
        f"af_{f['id']}" != row["id"]
        or l["id"] != row["division"]
        or l.get("season") != row["season"]
        or instant(f["date"]) != row["time"]
        or not instant(stamp)
        or instant(stamp) >= row["time"]
    ):
        return []
    quotes = []
    for book in obj.get("bookmakers") or []:
        for bet in book.get("bets") or []:
            kind = {"Match Winner": "1X2", "Goals Over/Under": "OU_GOALS", "Both Teams Score": "BTTS"}.get(
                bet.get("name")
            )
            if not kind:
                continue
            lines, conflicts = {}, set()
            for val in bet.get("values") or []:
                if val.get("suspended") or val.get("blocked"):
                    continue
                sel = str(val.get("value", "")).upper().strip()
                line = None
                if kind == "OU_GOALS":
                    mo = re.fullmatch(r"(OVER|UNDER) ([0-4]\.5)", sel)
                    if not mo:
                        continue
                    sel, line = mo[1], float(mo[2])
                nums = lines.setdefault(line, {})
                if sel in nums and nums[sel] != val.get("odd"):
                    conflicts.add(line)
                nums[sel] = val.get("odd")
            for line, nums in lines.items():
                q = market(kind, line, book.get("name"), nums, stamp, row["id"])
                if q and line not in conflicts:
                    quotes.append(dict(q, quoteSource="API-Football", timestampKind="updated"))
    return quotes


async def fetch_api(pending=()):
    if not CONFIG.api_football_key:
        return [], [], []
    if time.monotonic() < _pause:
        return [], [], ["API-Football · " + (_pause_reason or AF_HEALTH.last_error or "Tạm dừng kết nối lại.")]
    now = utcnow()
    current = now.year - (now.month < 7)
    matches, finished, warnings = [], [], []
    async with httpx.AsyncClient(timeout=12) as client:
        for token in dict.fromkeys(CONFIG.leagues.split(",")):
            if not token.strip():
                continue
            old = _blocked.get(token)
            if old and time.monotonic() < old[0]:
                warnings.append(old[1])
                continue
            try:
                league, _, year = token.strip().partition(":")
                league, year = int(league), int(year or current)
                params = {"league": league, "season": year}
                data = await request(client, "fixtures", params, 900)
                rows = {}
                bad, conflicts = 0, set()
                for raw in data["response"]:
                    try:
                        r = parse_fixture(raw, league, year)
                        if r["id"] in rows and r != rows[r["id"]]:
                            conflicts.add(r["id"])
                        rows[r["id"]] = r
                    except (KeyError, ValueError, TypeError):
                        bad += 1
                for mid in conflicts:
                    rows.pop(mid, None)
                if bad or conflicts:
                    warnings.append(f"Giải {league} bỏ {bad + len(conflicts)} dòng lỗi.")
                if not rows:
                    warnings.append(f"Giải {league} chưa có dữ liệu mùa {year}.")
                    continue
                history = [r for r in rows.values() if "hg" in r and r["time"] < now]
                SEASON_HISTORY[(league, year)] = history
                finished.extend(event(r, "API-Football", now, "FT") for r in history if r["id"] in pending)
                for row in rows.values():
                    if row["state"] in ("CANC", "ABD") and row["id"] in pending:
                        m = event(row, "API-Football", now)
                        m.update(
                            state="CANCELLED" if row["state"] == "CANC" else "ABANDONED",
                            displayStage=row["state"],
                        )
                        finished.append(m)
                upcoming = [
                    r
                    for r in rows.values()
                    if r["state"] == "NS" and now < r["time"] < now + timedelta(days=7)
                ]
                if not upcoming:
                    continue
                price_map = {}
                try:
                    for obj in await all_pages(client, params):
                        mid = f"af_{obj['fixture']['id']}"
                        if mid in rows and rows[mid]["state"] == "NS":
                            price_map.setdefault(mid, []).extend(parse_quotes(obj, rows[mid]))
                except Exception as exc:
                    price_map.clear()
                    warnings.append(f"Thiếu bảng giá API-Football. {describe(exc)}")
                for r in upcoming:
                    m = event(r, "API-Football", now)
                    m.update(season=year, quotes=price_map.get(r["id"], []))
                    add_history(m, history, now)
                    matches.append(m)
            except Exception as exc:
                msg = describe(exc)
                if isinstance(exc, ValueError) and not isinstance(exc, FeedError):
                    msg = "Kiểm tra cấu hình giải và định dạng phản hồi."
                warnings.append(msg)
                _blocked[token] = (time.monotonic() + 900, msg)
                if (
                    time.monotonic() < _pause
                    or "Khóa" in msg
                    or isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code in (401, 403)
                ):
                    break
    warnings = list(dict.fromkeys(warnings))
    if warnings:
        AF_HEALTH.mark_failure(" ".join(warnings))
    else:
        AF_HEALTH.mark_success()
    return matches, finished, ["API-Football · " + s for s in warnings]


async def load_lineups(m):
    async with httpx.AsyncClient(timeout=10) as client:
        data = await request(client, "fixtures/lineups", {"fixture": int(m["id"][3:])}, 600)
    for side in ("home", "away"):
        lineup = next((r for r in data["response"] if r["team"]["id"] == m[side]["teamId"]), {})
        m[side]["formation"] = lineup.get("formation")
    return all(m[side].get("formation") for side in ("home", "away"))
