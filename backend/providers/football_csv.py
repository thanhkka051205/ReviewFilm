"""Public Football-Data UK CSV, times in UK local time. No synthetic market prices."""

import asyncio
import csv
import hashlib
import io
import math
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from backend.config import CONFIG
from backend.core.history import add_history
from backend.core.markets import market
from backend.providers.base import ProviderHealth
from backend.providers.feeds import event, utcnow
from backend.providers.scoreboard import SCOREBOARD_HEALTH, attach, key, load_board

BASE = "https://football-data.co.uk/"
UK = ZoneInfo("Europe/London")
CSV_HEALTH = ProviderHealth(
    "football_csv", "Football-Data.co.uk • CSV", ["fixtures", "FT", "1X2", "O/U 2.5", "xG"]
)
LEAGUES = {
    "E0": "Anh · Premier League",
    "E1": "Anh · Championship",
    "E2": "Anh · League One",
    "E3": "Anh · League Two",
    "EC": "Anh · National League",
    "SP1": "Tây Ban Nha · La Liga",
    "SP2": "Tây Ban Nha · Segunda",
    "D1": "Đức · Bundesliga",
    "D2": "Đức · Bundesliga 2",
    "I1": "Ý · Serie A",
    "I2": "Ý · Serie B",
    "F1": "Pháp · Ligue 1",
    "F2": "Pháp · Ligue 2",
    "N1": "Hà Lan · Eredivisie",
    "B1": "Bỉ · Pro League",
    "P1": "Bồ Đào Nha · Liga Portugal",
    "G1": "Hy Lạp · Super League",
    "T1": "Thổ Nhĩ Kỳ · Süper Lig",
    "SC0": "Scotland · Premiership",
    "SC1": "Scotland · Championship",
    "SC2": "Scotland · League One",
    "SC3": "Scotland · League Two",
}
BOOKS = {
    "B365": "Bet365",
    "BFD": "Betfred",
    "BV": "BetVictor",
    "BW": "Bwin",
    "PP": "Paddy Power",
    "SKB": "Sky Bet",
    "LB": "Ladbrokes",
    "BMGM": "BetMGM",
    "CL": "Coral",
    "WH": "William Hill",
    "PS": "Pinnacle",
}
_cache = {}


def season(year):
    return f"{year % 100:02d}{(year + 1) % 100:02d}"


def parse_csv(content, results=False, division=None):
    try:
        data = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        data = content.decode("cp1252")
    reader = csv.DictReader(io.StringIO(data))
    required = {"Div", "Date", "Time", "HomeTeam", "AwayTeam"}
    if results:
        required.update(("FTHG", "FTAG"))
    if not required <= set(reader.fieldnames or []):
        raise ValueError("Sai định dạng tệp trận đấu")
    rows, conflicts = {}, set()
    rejected = 0
    for raw in reader:
        try:
            div = raw["Div"].strip()
            if div not in LEAGUES or (division and division != div):
                raise ValueError
            home, away = (raw[k].strip() for k in ("HomeTeam", "AwayTeam"))
            if not home or not away or home == away:
                raise ValueError
            dt = datetime.strptime(raw["Date"] + " " + raw["Time"], "%d/%m/%Y %H:%M").replace(tzinfo=UK)
            mid = "uk_" + div + "_" + hashlib.sha256(f"{dt.date()}|{home}|{away}".encode()).hexdigest()[:24]
            row = dict(
                id=mid,
                division=div,
                home=home,
                away=away,
                homeName=home,
                awayName=away,
                time=dt.astimezone(timezone.utc),
                league=LEAGUES[div],
                raw=raw,
                url=BASE + "fixtures.csv",
            )
            if results:
                hg, ag = int(raw["FTHG"]), int(raw["FTAG"])
                if (
                    min(hg, ag) < 0
                    or max(hg, ag) > 40
                    or raw.get("FTR") not in ("", None, "H" if hg > ag else "A" if ag > hg else "D")
                ):
                    raise ValueError
                row.update(hg=hg, ag=ag)
                for field, column in (("hx", "HxG"), ("ax", "AxG")):
                    try:
                        x = float(raw.get(column, ""))
                        if math.isfinite(x) and 0 <= x <= 20:
                            row[field] = x
                    except (TypeError, ValueError):
                        pass
            if mid in rows and rows[mid] != row:
                conflicts.add(mid)
            rows[mid] = row
        except (TypeError, ValueError, AttributeError, KeyError):
            rejected += 1
    for mid in conflicts:
        rows.pop(mid, None)
    return sorted(rows.values(), key=lambda x: x["time"]), rejected + len(conflicts)


def prices(row, stamp):
    if not stamp:
        return []
    raw = row["raw"]
    out = []
    for prefix, book in BOOKS.items():
        for kind, line, cols in (
            ("1X2", None, {"HOME": "H", "DRAW": "D", "AWAY": "A"}),
            ("OU_GOALS", 2.5, {"OVER": ">2.5", "UNDER": "<2.5"}),
        ):
            p = "P" if prefix == "PS" and line else prefix
            if not raw.get(p + next(iter(cols.values()))):
                continue
            q = market(kind, line, book, {k: raw.get(p + v) for k, v in cols.items()}, stamp, row["id"])
            if q:
                out.append(q)
    return out


def download(path):
    with urlopen(
        Request(
            BASE + path,
            headers={"User-Agent": "PitchMind/6.1 (football dashboard)", "Accept": "text/csv,*/*"},
        ),
        timeout=12,
    ) as resp:
        content = resp.read(4_000_001)
        if len(content) > 4_000_000:
            raise ValueError("Tệp vượt giới hạn")
        try:
            stamp = (
                parsedate_to_datetime(resp.headers.get("Last-Modified", ""))
                .astimezone(timezone.utc)
                .isoformat()
            )
        except (TypeError, ValueError, OverflowError):
            stamp = None
        return content, stamp


async def get_file(path, division=None):
    ttl = 3600 if division else 600
    cached = _cache.get(path)
    if cached and time.monotonic() - cached[0] < ttl:
        return cached[1]
    for attempt in range(2):
        try:
            content, stamp = await asyncio.to_thread(download, path)
            rows, bad = parse_csv(content, bool(division), division)
            if not rows:
                raise ValueError("Tệp không có hàng hợp lệ")
            for r in rows:
                r["url"] = BASE + path
            data = rows, stamp, bad, utcnow()
            _cache[path] = (time.monotonic(), data)
            return data
        except (OSError, ValueError, csv.Error):
            if attempt:
                raise
            await asyncio.sleep(0.5)


def schedule_from_board(ev, history):
    # A schedule row can only be reconciled against CSV if both names are unique.
    div = ev["division"]
    teams = {r[t] for r in history if r["division"] == div for t in ("home", "away")}
    mapped = {}
    for side in ("home", "away"):
        options = {name for name in teams if key(div, name) in ev["names"][side]}
        if len(options) != 1:
            return None
        mapped[side] = options.pop()
    home, away = mapped["home"], mapped["away"]
    if home == away:
        return None
    day = ev["time"].astimezone(UK).date()
    mid = "uk_" + div + "_" + hashlib.sha256(f"{day}|{home}|{away}".encode()).hexdigest()[:24]
    return dict(
        id=mid,
        division=div,
        league=LEAGUES[div],
        home=home,
        away=away,
        homeName=home,
        awayName=away,
        url="https://www.espn.com/soccer/scoreboard",
        time=ev["time"],
        raw={},
    )


async def fetch_csv(pending=()):
    """Return upcoming matches and final scores needed by pending IDs, even after a date rollover."""
    now = utcnow()
    warnings, matches, finished = [], [], []
    fixtures, stamp, pulled = [], None, now
    try:
        schedule, stamp, bad, pulled = await get_file("fixtures.csv")
        fixtures = [r for r in schedule if now < r["time"] < now + timedelta(days=7)]
        if bad:
            warnings.append(f"Bỏ {bad} dòng lịch lỗi/trùng.")
        if not fixtures:
            warnings.append("Tệp CSV chưa có trận sắp đá.")
        if not stamp or not timedelta() <= now - datetime.fromisoformat(stamp) <= timedelta(
            hours=CONFIG.csv_max_hours
        ):
            warnings.append(f"Đã bỏ giá CSV quá {CONFIG.csv_max_hours} giờ hoặc thiếu thời điểm hợp lệ.")
    except Exception as exc:
        warnings.append(f"Không tải được lịch CSV ({type(exc).__name__}).")
    recover = []
    if not fixtures:
        incoming = await load_board([now, now + timedelta(days=1)])
        recover = [e for e in incoming if e["scheduled"] and now < e["time"] < now + timedelta(days=2)]
    divs = {r["division"] for r in fixtures} | {e["division"] for e in recover}
    divs.update(
        mid.split("_")[1] for mid in pending if mid.startswith("uk_") and mid.split("_")[1] in LEAGUES
    )
    year = now.year - (now.month < 7)
    sem = asyncio.Semaphore(4)

    async def league(div):
        async with sem:
            try:
                rows, _, bad, _ = await get_file(f"mmz4281/{season(year)}/{div}.csv", div)
                if bad:
                    warnings.append(f"{div} bỏ {bad} kết quả lỗi.")
            except Exception:
                warnings.append(f"Thiếu kết quả mùa hiện tại của {div}.")
                rows = []
            targets = [r for r in fixtures if r["division"] == div]
            try:
                older, _, _, _ = await get_file(f"mmz4281/{season(year - 1)}/{div}.csv", div)
                if rows or not targets:
                    rows = older + rows
                else:
                    rows = [r for r in older if r["id"] in pending]
            except Exception:
                warnings.append(f"Thiếu mùa trước của {div}.")
            for r in rows:
                if r["id"] in pending and r["time"] + timedelta(hours=2) < now:
                    finished.append(event(r, "Football-Data.co.uk", now, "FT"))
            if recover:
                for ev in recover:
                    if ev["division"] == div:
                        candidate = schedule_from_board(ev, rows)
                        if candidate:
                            targets.append(candidate)
            for r in targets:
                if any(rr["id"] == r["id"] for rr in rows):
                    warnings.append(f"{div} xung đột trạng thái.")
                    continue
                m = event(r, "ESPN" if recover else "Football-Data.co.uk", now)
                if not recover:
                    m.update(quotes=prices(r, stamp), oddsFileAt=stamp, fetchedAt=pulled.isoformat())
                add_history(m, rows, now)
                matches.append(m)

    board, *_ = await asyncio.gather(
        load_board([r["time"] for r in fixtures], fixtures), *(league(d) for d in sorted(divs))
    )
    if recover:
        board = recover
        if matches:
            warnings.append("Đang dùng lịch ESPN và lịch sử CSV đã đối chiếu tên đội.")
    if warnings and matches:
        CSV_HEALTH.note(" ".join(warnings))
    elif warnings:
        CSV_HEALTH.mark_failure(" ".join(warnings))
    else:
        CSV_HEALTH.mark_success()
    for match in matches:
        attach(match, board)
    if fixtures and not any(q.get("quoteSource") == "ESPN" for m in matches for q in m["quotes"]):
        warnings.append("ESPN · " + (SCOREBOARD_HEALTH.last_error or "Chưa có giá khớp lịch."))
    return sorted(matches, key=lambda m: m["kickoffUtc"]), finished, warnings
