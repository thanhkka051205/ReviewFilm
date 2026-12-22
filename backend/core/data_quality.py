"""
PitchMind AI Pro V6.1 — Data Provenance & Quality Engine
Enforces strict separation between VERIFIED, OBSERVED, DERIVED, ESTIMATED,
MISSING, STALE, CONFLICTED, and UNSUPPORTED data.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from math import isfinite
from typing import Any, Dict, Optional

from backend.core.history import MIN_SAMPLE
from backend.core.markets import MIN_SCORE, UPCOMING, inspect_odds, instant


class DataStatus(str, Enum):
    VERIFIED = "VERIFIED"
    OBSERVED = "OBSERVED"
    DERIVED = "DERIVED"
    ESTIMATED = "ESTIMATED"
    MISSING = "MISSING"
    STALE = "STALE"
    CONFLICTED = "CONFLICTED"
    UNSUPPORTED = "UNSUPPORTED"


@dataclass
class TrackedField:
    value: Any
    status: DataStatus
    source: str
    url: Optional[str] = None
    fetched_at: Optional[str] = None
    analyzer_version: str = "6.1.0"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "value": self.value,
            "status": self.status.value,
            "source": self.source,
            "url": self.url,
            "fetchedAt": self.fetched_at or datetime.now(timezone.utc).isoformat(),
            "analyzerVersion": self.analyzer_version,
        }


def evaluate_data_quality(match, min_threshold=MIN_SCORE, now=None, checked=None):
    now = now or datetime.now(timezone.utc)
    threshold = max(MIN_SCORE, min_threshold)
    home, away = match["home"], match["away"]
    teams = (home, away)
    quotes, odds_error = checked if checked is not None else inspect_odds(match, now)
    identity = (
        all(match.get(k) for k in ("id", "source", "league", "dateKey", "division"))
        and not match.get("kickoffUnconfirmed")
        and instant(match.get("kickoffUtc"))
        and all(t.get("name") for t in teams)
        and home["name"] != away["name"]
        and match.get("state") in UPCOMING
        and not match.get("isLive")
        and match.get("homeScore") is None
        and match.get("awayScore") is None
    )
    samples = all(
        t.get("sample", 0) >= MIN_SAMPLE
        and len(t.get("form") or []) >= 5
        and set(t["form"]) <= {"W", "D", "L"}
        and instant(t.get("lastResult"))
        and 0 < (now - instant(t["lastResult"])).total_seconds() <= 120 * 86400
        for t in teams
    )
    stats = (
        match.get("leagueSample", 0) >= 12
        and len(match.get("leagueGoals") or []) == 2
        and all(
            isinstance(n, (int, float)) and isfinite(n) and 0 <= n <= 20
            for n in [*match["leagueGoals"], *(t.get(k) for t in teams for k in ("goalsFor", "goalsAgainst"))]
        )
    )
    tests = [
        ("identity", 15, identity, "Định danh và lịch trước trận"),
        ("history", 20, samples, f"Ít nhất {MIN_SAMPLE} trận mỗi đội và có kết quả trong 120 ngày"),
        ("attackDefense", 15, stats, "Bàn thắng, bàn thua và dữ liệu giải"),
        ("odds", 20, bool(quotes), odds_error),
        ("sampleDepth", 10, all(t.get("sample", 0) >= 10 for t in teams), "10 trận gần nhất mỗi đội"),
        ("h2h", 10, match.get("h2h", {}).get("count"), "Lịch sử đối đầu"),
        ("xg", 5, all(t.get("xgSample", 0) >= MIN_SAMPLE for t in teams), "xG lịch sử của cả hai đội"),
        ("lineups", 5, all(t.get("formation") for t in teams), "Sơ đồ hai đội"),
    ]
    breakdown = {k: points if ok else 0 for k, points, ok, _ in tests}
    missing = [label for _, _, ok, label in tests if not ok]
    score = sum(breakdown.values())
    ready = bool(identity and samples and stats and quotes and score >= threshold)
    return dict(
        score=score,
        label="Đủ dữ liệu bắt buộc" if ready else "Chưa đủ điều kiện",
        canPredict=ready,
        threshold=threshold,
        breakdown=breakdown,
        missingFields=missing,
        hasHistory=bool(samples and stats),
        oddsError=odds_error,
        marketCount=len(quotes),
    )
