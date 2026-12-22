"""Server-only records. Save the observed prices and original inputs exactly once."""

import hashlib
import json
from datetime import datetime, timezone

from backend import __version__
from backend.backtesting.replay import metrics
from backend.config import CONFIG
from backend.core.markets import MIN_SCORE, instant
from backend.database.db import db_session, get_setting


def min_quality():
    try:
        val = int(get_setting("min_quality", str(CONFIG.min_data_quality_score)))
    except ValueError:
        val = CONFIG.min_data_quality_score
    return max(MIN_SCORE, min(100, val))


def snapshot(conn, pid, m, ai, ts):
    payload = {k: v for k, v in m.items() if k not in ("ai", "preMatchLock", "isFavorite")}
    conn.execute(
        "INSERT INTO prediction_snapshots (prediction_id,match_state,home_score,away_score,input_json,output_json,created_at) VALUES (?,?,?,?,?,?,?)",
        (
            pid,
            m.get("state", "SCHEDULED"),
            m.get("homeScore"),
            m.get("awayScore"),
            json.dumps(payload, ensure_ascii=False),
            json.dumps(ai, ensure_ascii=False),
            ts,
        ),
    )


def save_single(conn, m, auto):
    ai = m["ai"]
    pk = ai.get("primaryPick") if (auto or ai.get("marketOdds")) else (ai.get("primaryPick") or ai.get("modelPick"))
    now = datetime.now(timezone.utc)
    eligible = ai.get("canPredict") if auto else (ai.get("canPredict") or (pk and pk.get("isModelReference") and ai.get("dataQuality", {}).get("hasHistory")))
    if (
        not pk
        or not eligible
        or not instant(m.get("kickoffUtc"))
        or instant(m["kickoffUtc"]) <= now
    ):
        return None
    pid = f"v6_lock_{m['id']}"
    kind = "PRE_MATCH_LOCK"
    if not auto:
        # Reuse an identical auto-lock. A changed selection is tracked separately.
        row = conn.execute("SELECT * FROM predictions WHERE id=?", (pid,)).fetchone()
        if row and (row["market_type"], row["selection"], row["threshold"], row["market_odds"]) == (
            pk["marketType"],
            pk["selection"],
            pk.get("threshold"),
            pk.get("marketOdds"),
        ):
            return pid
        kind = "SNIPER"
        pid = "v6_saved_" + digest(
            [m["id"], pk["marketType"], pk["selection"], pk["threshold"], pk["bookmaker"], pk.get("marketOdds")]
        )
    ts = now.isoformat()
    insert = conn.execute(
        """INSERT OR IGNORE INTO predictions
        (id,match_id,match_name,prediction_kind,market_type,period,selection,threshold,model_prob,
         fair_odds,market_odds,data_quality_score,model_version,source,created_at)
         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            pid,
            m["id"],
            f"{m['home']['name']} vs {m['away']['name']}",
            kind,
            pk["marketType"],
            "FT",
            pk["selection"],
            pk["threshold"],
            pk["prob"],
            pk["fairOdds"],
            pk["marketOdds"],
            pk["score"],
            __version__,
            f"{pk['source']} · {pk['bookmaker']}",
            ts,
        ),
    )
    if insert.rowcount:
        snapshot(conn, pid, m, ai, ts)
    return pid


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:28]


def save_ticket(ticket):
    keys = sorted((l["matchId"], l["marketType"], l["selection"], l["threshold"]) for l in ticket["legs"])
    pid = "v6_parlay_" + digest([ticket["bookmaker"], keys])
    now = datetime.now(timezone.utc)
    if any(instant(l["kickoff"]) <= now for l in ticket["legs"]):
        return None
    n = ticket["size"]
    ts = now.isoformat()
    with db_session() as conn:
        insert = conn.execute(
            """INSERT OR IGNORE INTO predictions
            (id,match_id,match_name,prediction_kind,market_type,selection,model_prob,fair_odds,
             market_odds,data_quality_score,model_version,source,legs_json,created_at)
             VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                pid,
                "",
                ticket["title"],
                "PARLAY",
                f"PARLAY_{n}",
                f"{n}_LEGS",
                ticket["independentProb"],
                ticket["totalFairOdds"],
                ticket["totalMarketOdds"],
                ticket["score"],
                __version__,
                ticket["bookmaker"],
                json.dumps(ticket["legs"], ensure_ascii=False),
                ts,
            ),
        )
        if insert.rowcount:
            snapshot(conn, pid, {"legs": ticket["legs"]}, ticket, ts)
    return pid


def observed_rates(conn):
    rows = conn.execute(
        """SELECT p.prediction_kind,p.status,EXISTS(
        SELECT 1 FROM audit_logs a WHERE a.action='MANUAL_SETTLE' AND a.entity_id=p.id) AS manual
        FROM predictions p WHERE p.model_version IN (?,'6.0.0') AND p.prediction_kind IN ('PRE_MATCH_LOCK','PARLAY')""",
        (__version__,),
    ).fetchall()
    out = {}
    for key, kind in (("singles", "PRE_MATCH_LOCK"), ("parlays", "PARLAY")):
        group = [r for r in rows if r["prediction_kind"] == kind and not r["manual"]]
        settled = [r["status"] == "WON" for r in group if r["status"] in ("WON", "LOST")]
        out[key] = {
            **metrics(settled),
            "pending": sum(r["status"] in ("PENDING", "UNVERIFIED") for r in group),
        }
    return out
