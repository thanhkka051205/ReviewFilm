"""
PitchMind AI Pro V5.0 — Structured Result Reconciliation Engine
Uses typed fields (market_type, period, selection, threshold, settlement_rule)
instead of brittle unstructured text parsing.
Handles WON, LOST, PENDING, VOID, CANCELLED, POSTPONED, UNVERIFIED, and Parlay 1-loss rule.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from datetime import timedelta
from backend.core.identity import normalize_team_name
from backend.core.state_machine import TERMINAL_NON_PLAYED_STATES, MatchState
from backend.database.db import db_session
from backend.models.elo import update_elo_from_result
from backend.monitoring.logger import LOGGER


def evaluate_structured_prediction(
    market_type: str,
    selection: str,
    threshold: Optional[float],
    match: Dict[str, Any],
) -> str:
    """Returns WON | LOST | PENDING | VOID | UNVERIFIED."""
    state_str = match.get("state", "UNKNOWN")
    try:
        state = MatchState(state_str)
    except ValueError:
        state = MatchState.UNKNOWN

    if state in (MatchState.POSTPONED, MatchState.SUSPENDED):
        return "PENDING"
    if state in TERMINAL_NON_PLAYED_STATES:
        return "VOID"

    is_ft = state == MatchState.FINISHED
    if not is_ft:
        return "PENDING"

    hs = match.get("homeScore")
    as_ = match.get("awayScore")
    if hs is None or as_ is None:
        return "UNVERIFIED" if is_ft else "PENDING"

    hs_i, as_i = int(hs), int(as_)
    tot_goals = hs_i + as_i
    mt = (market_type or "").upper()
    sel = (selection or "").upper()

    if mt == "OU_GOALS" and threshold is not None:
        th = float(threshold)
        if sel == "OVER":
            if tot_goals > th + 0.25:
                return "WON"
            if is_ft:
                return "WON" if tot_goals > th else ("VOID" if tot_goals == th else "LOST")
            return "PENDING"
        if sel == "UNDER":
            if tot_goals > th + 0.25:
                return "LOST"
            if is_ft:
                return "WON" if tot_goals < th else ("VOID" if tot_goals == th else "LOST")
            return "PENDING"

    if mt == "BTTS":
        both = hs_i > 0 and as_i > 0
        if sel == "YES":
            return "WON" if both else ("LOST" if is_ft else "PENDING")
        if sel == "NO":
            return "LOST" if both else ("WON" if is_ft else "PENDING")

    if mt == "1X2":
        if not is_ft:
            return "PENDING"
        if sel == "HOME":
            return "WON" if hs_i > as_i else "LOST"
        if sel == "AWAY":
            return "WON" if as_i > hs_i else "LOST"
        if sel == "DRAW":
            return "WON" if hs_i == as_i else "LOST"

    if mt == "CORNERS" and threshold is not None:
        ls = match.get("liveStats", {})
        if not ls.get("synced") or ls.get("corners") is None:
            return "UNVERIFIED" if is_ft else "PENDING"
        c = int(ls["corners"])
        th = float(threshold)
        if sel == "OVER":
            return "WON" if c > th else ("LOST" if is_ft else "PENDING")
        if sel == "UNDER":
            return "LOST" if c > th else ("WON" if is_ft else "PENDING")

    if mt == "CARDS" and threshold is not None:
        ls = match.get("liveStats", {})
        if not ls.get("synced") or ls.get("cards") is None:
            return "UNVERIFIED" if is_ft else "PENDING"
        k = int(ls["cards"])
        th = float(threshold)
        if sel == "OVER":
            return "WON" if k > th else ("LOST" if is_ft else "PENDING")
        if sel == "UNDER":
            return "LOST" if k > th else ("WON" if is_ft else "PENDING")

    return "PENDING"



def _team_pair_keys(home_name: str, away_name: str, date_str: str):
    if not home_name or not away_name or not date_str:
        return []
    hn = normalize_team_name(home_name).canonical_name
    an = normalize_team_name(away_name).canonical_name
    try:
        base_d = datetime.strptime(date_str[:10], "%Y-%m-%d").date()
        dates = [(base_d + timedelta(days=d)).isoformat() for d in (0, -1, 1)]
    except ValueError:
        dates = [date_str[:10]]
    return [(dk, hn, an) for dk in dates]


def _build_match_lookup(matches: List[Dict[str, Any]]):
    by_id = {m["id"]: m for m in matches if m.get("id")}
    by_pair = {}
    for m in matches:
        h = (m.get("home") or {}).get("name") or ""
        a = (m.get("away") or {}).get("name") or ""
        dk = m.get("dateKey") or (m.get("kickoffUtc") or "")[:10]
        if h and a and dk:
            key = (dk[:10], normalize_team_name(h).canonical_name, normalize_team_name(a).canonical_name)
            # Prefer FINISHED matches if multiple sources exist
            prev = by_pair.get(key)
            if not prev or m.get("state") == MatchState.FINISHED.value:
                by_pair[key] = m
    return by_id, by_pair


def _find_match(by_id, by_pair, match_id: Optional[str], match_name: str, date_hint: str, allow_pair_fallback: bool = False):
    if match_id and match_id in by_id:
        return by_id[match_id]
    if allow_pair_fallback and " vs " in (match_name or ""):
        h, a = match_name.split(" vs ", 1)
        for k in _team_pair_keys(h.strip(), a.strip(), date_hint):
            if k in by_pair:
                return by_pair[k]
    return None


def reconcile_all_predictions(matches: List[Dict[str, Any]], db_path: Optional[Path] = None, allow_pair_fallback: bool = False) -> int:
    """Reconcile all PENDING predictions in SQLite against current live/finished matches."""
    by_id, by_pair = _build_match_lookup(matches)
    now = datetime.now(timezone.utc).isoformat()
    updated = 0
    elo_queue = []

    with db_session(db_path) as conn:
        for m in matches:
            if (
                m.get("state") == MatchState.FINISHED.value
                and m.get("homeScore") is not None
                and m.get("awayScore") is not None
            ):
                done = conn.execute(
                    "SELECT 1 FROM audit_logs WHERE action='ELO_UPDATED' AND entity_id=?", (m["id"],)
                ).fetchone()
                if not done:
                    elo_queue.append(
                        (
                            m["id"],
                            m["home"]["name"],
                            m["away"]["name"],
                            int(m["homeScore"]),
                            int(m["awayScore"]),
                        )
                    )
                    conn.execute(
                        "INSERT INTO audit_logs (action, entity_id, detail, created_at) VALUES (?, ?, ?, ?)",
                        ("ELO_UPDATED", m["id"], f"{m['homeScore']}-{m['awayScore']}", now),
                    )

        rows = conn.execute("SELECT * FROM predictions WHERE status IN ('PENDING','UNVERIFIED')").fetchall()
        for row in rows:
            pid = row["id"]
            kind = row["prediction_kind"]
            if kind == "PARLAY" and row["legs_json"]:
                legs = json.loads(row["legs_json"])
                any_lost = False
                all_won = True
                lost_info = ""
                legs_changed = False
                for lg in legs:
                    lm = _find_match(by_id, by_pair, lg.get("matchId"), lg.get("matchName", ""), (lg.get("kickoff") or row["created_at"])[:10], allow_pair_fallback)
                    if lm:
                        prefix = "FT" if lm.get("state") == "FINISHED" else lm.get("displayStage", "")
                        if lm.get("homeScore") is not None:
                            lg["actual"] = f"{prefix} ({lm['homeScore']}-{lm['awayScore']})"
                        lres = evaluate_structured_prediction(
                            lg.get("marketType", ""), lg.get("selection", ""), lg.get("threshold"), lm
                        )
                        if lres in ("WON", "LOST", "VOID") and lg.get("status") != lres:
                            lg["status"] = lres
                            legs_changed = True
                    if lg.get("status") == "LOST":
                        any_lost = True
                        lost_info = f"{lg.get('matchName')} ({lg.get('actual', 'Thua')})"
                    if lg.get("status") not in ("WON", "VOID"):
                        all_won = False

                voided = all(l.get("status") == "VOID" for l in legs)
                new_status = "VOID" if voided else "LOST" if any_lost else ("WON" if all_won else "PENDING")
                new_actual = (
                    f"THUA CẢ TỔ HỢP (Gãy: {lost_info})"
                    if any_lost
                    else (
                        f"THẮNG ĐỦ {len(legs)}/{len(legs)}"
                        if all_won
                        else f"{sum(1 for l in legs if l.get('status') == 'WON')}/{len(legs)} thắng"
                    )
                )
                if new_status in ("WON", "VOID"):
                    new_actual = f"{sum(1 for l in legs if l.get('status') == 'WON')} thắng, {sum(1 for l in legs if l.get('status') == 'VOID')} hủy"
                if legs_changed or new_status != row["status"]:
                    conn.execute(
                        "UPDATE predictions SET legs_json=?, status=?, actual_result=?, settled_at=? WHERE id=?",
                        (
                            json.dumps(legs, ensure_ascii=False),
                            new_status,
                            new_actual,
                            now if new_status != "PENDING" else None,
                            pid,
                        ),
                    )
                    updated += 1
            else:
                m = _find_match(by_id, by_pair, row["match_id"], row["match_name"] or "", (row["created_at"] or "")[:10], allow_pair_fallback)
                if m:
                    res = evaluate_structured_prediction(
                        row["market_type"], row["selection"], row["threshold"], m
                    )
                    if res == "PENDING":
                        continue
                    actual = (
                        f"{m.get('homeScore', '-')}-{m.get('awayScore', '-')} ({m.get('displayStage', '')})"
                    )
                    if res != "PENDING" or actual != row["actual_result"]:
                        conn.execute(
                            "UPDATE predictions SET status=?, actual_result=?, settled_at=? WHERE id=?",
                            (res, actual, now if res != "PENDING" else None, pid),
                        )
                        updated += 1

    # Apply Elo updates outside the reconciliation transaction to avoid nested SQLite write locks
    for _, h_name, a_name, hs, as_ in elo_queue:
        update_elo_from_result(h_name, a_name, hs, as_, db_path=db_path)

    if updated:
        LOGGER.info(f"Reconciled {updated} prediction records.")
    return updated
