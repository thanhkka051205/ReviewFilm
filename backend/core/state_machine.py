"""
PitchMind AI Pro V5.0 — Match State Machine
Handles all football match lifecycle states including stoppage time (45+7, 90+10),
half-time (HT / Giải lao), extra time, penalties, postponed, cancelled, suspended, abandoned.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class MatchState(str, Enum):
    SCHEDULED = "SCHEDULED"
    LINEUPS_AVAILABLE = "LINEUPS_AVAILABLE"
    FIRST_HALF = "FIRST_HALF"
    FIRST_HALF_STOPPAGE = "FIRST_HALF_STOPPAGE"
    HALF_TIME = "HALF_TIME"
    SECOND_HALF = "SECOND_HALF"
    SECOND_HALF_STOPPAGE = "SECOND_HALF_STOPPAGE"
    EXTRA_TIME = "EXTRA_TIME"
    PENALTIES = "PENALTIES"
    FINISHED = "FINISHED"
    POSTPONED = "POSTPONED"
    CANCELLED = "CANCELLED"
    SUSPENDED = "SUSPENDED"
    ABANDONED = "ABANDONED"
    UNKNOWN = "UNKNOWN"


LIVE_STATES = {
    MatchState.FIRST_HALF,
    MatchState.FIRST_HALF_STOPPAGE,
    MatchState.HALF_TIME,
    MatchState.SECOND_HALF,
    MatchState.SECOND_HALF_STOPPAGE,
    MatchState.EXTRA_TIME,
    MatchState.PENALTIES,
}

TERMINAL_NON_PLAYED_STATES = {
    MatchState.POSTPONED,
    MatchState.CANCELLED,
    MatchState.SUSPENDED,
    MatchState.ABANDONED,
}


@dataclass
class ParsedStage:
    state: MatchState
    minute: int
    stoppage_minute: int
    display_label: str
    is_live: bool


def parse_match_stage(raw_stage: str, force_live: bool = False, has_lineups: bool = False) -> ParsedStage:
    s = (raw_stage or "").strip()
    sl = s.lower()

    if any(k in sl for k in ["hoãn", "postponed", "postp"]):
        return ParsedStage(MatchState.POSTPONED, 0, 0, "Hoãn", False)
    if any(k in sl for k in ["hủy", "cancel"]):
        return ParsedStage(MatchState.CANCELLED, 0, 0, "Hủy", False)
    if any(k in sl for k in ["tạm dừng", "suspend", "interrupt"]):
        return ParsedStage(MatchState.SUSPENDED, 0, 0, "Tạm dừng", False)
    if any(k in sl for k in ["abandon", "bỏ dở"]):
        return ParsedStage(MatchState.ABANDONED, 0, 0, "Bỏ dở", False)

    if any(k in sl for k in ["kết thúc", "finished", "ft", "aet", "awarded", "xử thắng", "walkover"]):
        return ParsedStage(MatchState.FINISHED, 90, 0, "FT", False)
    if any(k in sl for k in ["luân lưu", "penalties", "pen"]):
        if "sau pen" in sl or "after pen" in sl:
            return ParsedStage(MatchState.FINISHED, 120, 0, "FT (Pen)", False)
        return ParsedStage(MatchState.PENALTIES, 120, 0, "Luân lưu", True)
    if any(k in sl for k in ["hiệp phụ", "extra time", "et"]):
        m = re.search(r"(\d+)", s)
        minute = int(m.group(1)) if m else 91
        return ParsedStage(MatchState.EXTRA_TIME, minute, 0, f"{minute}' (ET)", True)
    if any(k in sl for k in ["ht", "nghỉ", "giải lao", "giữa hiệp", "half time", "hết h1"]):
        return ParsedStage(MatchState.HALF_TIME, 45, 0, "HT", True)

    # Stoppage time patterns like 45+7, 90+10
    stoppage_m = re.search(r"(\d+)\s*\+\s*(\d+)", s)
    if stoppage_m:
        base = int(stoppage_m.group(1))
        extra = int(stoppage_m.group(2))
        if base <= 45:
            return ParsedStage(MatchState.FIRST_HALF_STOPPAGE, 45, extra, f"45+{extra}'", True)
        return ParsedStage(MatchState.SECOND_HALF_STOPPAGE, 90, extra, f"90+{extra}'", True)

    # A visible kickoff clock is never a live minute, even on a live-list page.
    if re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d", s):
        return ParsedStage(MatchState.LINEUPS_AVAILABLE if has_lineups else MatchState.SCHEDULED, 0, 0, s, False)

    # Regular minute like 37' or 82'
    if "'" in s or (force_live and re.fullmatch(r"\d{1,3}", s)):
        m = re.search(r"(\d+)", s)
        if m:
            minute = int(m.group(1))
            if minute <= 45:
                return ParsedStage(MatchState.FIRST_HALF, minute, 0, f"{minute}'", True)
            if minute <= 90:
                return ParsedStage(MatchState.SECOND_HALF, minute, 0, f"{minute}'", True)
            return ParsedStage(MatchState.SECOND_HALF_STOPPAGE, 90, minute - 90, f"90+{minute - 90}'", True)
        return ParsedStage(MatchState.UNKNOWN, 0, 0, s or "Chưa rõ", False)

    # Kickoff time HH:MM
    if re.match(r"^\d{1,2}:\d{2}$", s):
        st = MatchState.LINEUPS_AVAILABLE if has_lineups else MatchState.SCHEDULED
        return ParsedStage(st, 0, 0, s, False)

    if s:
        st = MatchState.LINEUPS_AVAILABLE if has_lineups else MatchState.SCHEDULED
        return ParsedStage(st, 0, 0, s, False)
    return ParsedStage(MatchState.UNKNOWN, 0, 0, "Chưa rõ", False)
