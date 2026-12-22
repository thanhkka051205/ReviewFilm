"""Shared normalized event shape. Keep source-native identifiers for settlement."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from backend.config import CONFIG
from backend.providers.flashscore_provider import _build_truthful_match, _vn_date_label


def utcnow():
    return datetime.now(timezone.utc)


def event(row, source, now, stage=None):
    tz = ZoneInfo(CONFIG.timezone)
    local = row["time"].astimezone(tz)
    offset = (local.date() - now.astimezone(tz).date()).days
    item = dict(
        id=row["id"],
        source=source,
        league=row["league"],
        home=row["homeName"],
        away=row["awayName"],
        stage=stage or local.strftime("%H:%M"),
        hs=row.get("hg"),
        as_=row.get("ag"),
    )
    m = _build_truthful_match(item, False, local.date().isoformat(), _vn_date_label(local, offset), offset)
    m.update(
        url=row.get("url"),
        division=row["division"],
        kickoffUtc=row["time"].isoformat(),
        fetchedAt=now.isoformat(),
        quotes=[],
    )
    for side in ("home", "away"):
        m[side]["teamId"] = row[side]
    return m
