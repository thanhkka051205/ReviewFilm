"""Normalized FT prices and the shared publication policy."""

from datetime import datetime, timezone
from math import isfinite
from statistics import median

from backend.config import CONFIG

MIN_SCORE, MIN_PROB, MIN_SINGLE, MIN_LEG = 70, 80.0, 1.50, 1.20
UPCOMING = ("SCHEDULED", "LINEUPS_AVAILABLE")
OPTIONS = {"1X2": ("HOME", "DRAW", "AWAY"), "OU_GOALS": ("OVER", "UNDER"), "BTTS": ("YES", "NO")}


def instant(value):
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return d.astimezone(timezone.utc) if d.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


def market(kind, line, book, prices, updated, fixture_id):
    """One complete market from one bookmaker. No mixing periods or goal lines."""
    if not book or not instant(updated) or kind not in OPTIONS or set(prices) != set(OPTIONS[kind]):
        return None
    if kind == "OU_GOALS":
        if line not in (0.5, 1.5, 2.5, 3.5, 4.5):
            return None
    elif line is not None:
        return None
    try:
        nums = {k: float(v) for k, v in prices.items()}
    except (ValueError, TypeError, OverflowError):
        return None
    if not all(isfinite(v) and 1 < v <= 1000 for v in nums.values()):
        return None
    if not 0.97 <= sum(1 / v for v in nums.values()) <= 1.30:
        return None
    return dict(
        marketType=kind,
        threshold=line,
        bookmaker=book,
        prices=nums,
        updatedAt=updated,
        fixtureId=fixture_id,
        period="FT",
    )


def inspect_odds(m, now):
    expiry = CONFIG.api_max_hours if m.get("source") == "API-Football" else CONFIG.csv_max_hours
    seen, bad = {}, set()
    kickoff = instant(m.get("kickoffUtc"))
    fetched = instant(m.get("fetchedAt"))
    if m.get("kickoffUnconfirmed"):
        return [], "Chưa xác nhận giờ đá từ nguồn có giờ chính xác."
    if m.get("scheduleConflict"):
        return [], "Nguồn lịch mâu thuẫn về giờ đá hoặc trạng thái."
    if m.get("syncFailed") or not fetched or not 0 <= (now - fetched).total_seconds() <= 3600:
        return [], "Chưa đồng bộ nguồn thành công trong 60 phút qua."
    if not kickoff or kickoff <= now:
        return [], "Thiếu giờ đá hoặc trận đã bắt đầu."
    expired = 0
    for row in m.get("quotes") or []:
        if row.get("fixtureId") != m.get("id") or row.get("period") != "FT":
            continue
        ts = instant(row.get("updatedAt"))
        ttl = {"ESPN": 1200, "The Odds API": 3600}.get(row.get("quoteSource"), expiry * 3600)
        if ts and (now - ts).total_seconds() > ttl:
            expired += 1
        if not ts or not 0 <= (now - ts).total_seconds() <= ttl:
            continue
        q = market(
            row.get("marketType"),
            row.get("threshold"),
            row.get("bookmaker"),
            row.get("prices") or {},
            row.get("updatedAt"),
            m["id"],
        )
        if q:
            q.update(
                quoteSource=row.get("quoteSource", m.get("source")),
                timestampKind=row.get("timestampKind", "updated"),
                eventId=row.get("eventId"),
            )
            key = (q["bookmaker"], q["marketType"], q["threshold"])
            if key in seen and seen[key] != q:
                bad.add(key)
            seen[key] = q
    valid = [v for k, v in seen.items() if k not in bad]
    if valid:
        return valid, ""
    if expired:
        return [], "Giá đã hết hạn. Chưa nhận được bảng giá mới phù hợp."
    if m.get("quotes"):
        return [], "Giá sai mã trận, sai thời điểm hoặc mâu thuẫn."
    return [], "Chưa có bộ odds thị trường hợp lệ."


def consensus(quotes):
    """Remove the overround per bookmaker before taking a normalized median."""
    groups = {}
    for row in quotes:
        p = {k: 1 / v for k, v in row["prices"].items()}
        z = sum(p.values())
        groups.setdefault((row["marketType"], row["threshold"]), []).append({k: v / z for k, v in p.items()})
    result = {}
    for key, rows in groups.items():
        p = {k: median(r[k] for r in rows) for k in rows[0]}
        z = sum(p.values())
        result[key] = {k: v / z for k, v in p.items()}
    return result


def passes(prob, odds, score, floor, min_quality=MIN_SCORE):
    return (
        isfinite(prob)
        and MIN_PROB <= prob <= 100
        and isfinite(odds)
        and floor <= odds <= 1000
        and max(min_quality, MIN_SCORE) <= score <= 100
    )
