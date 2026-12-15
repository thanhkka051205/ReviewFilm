"""
PitchMind AI Pro V5.0 — Safe JSON-to-SQLite Migration
Preserves all existing history, favorites, preMatchLocks, and teamIntel from pitchmind_store.json
with automatic backup before migration.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from backend.config import BACKUP_DIR
from backend.database.db import db_session, init_db
from backend.monitoring.logger import LOGGER


def migrate_from_json_if_exists(json_path: Path, db_path: Optional[Path] = None) -> int:
    init_db(db_path)
    if not json_path.exists():
        return 0

    # Backup original JSON before migrating
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = BACKUP_DIR / f"pitchmind_store_backup_{ts}.json"
    shutil.copy2(json_path, backup_file)

    data = json.loads(json_path.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).isoformat()
    migrated = 0

    with db_session(db_path) as conn:
        for team in data.get("favorites", []):
            conn.execute(
                "INSERT OR IGNORE INTO favorites (entity_type, entity_name, created_at) VALUES (?, ?, ?)",
                ("TEAM", team.strip(), now),
            )
            migrated += 1

        for tkey, intel in data.get("teamIntel", {}).items():
            conn.execute(
                "INSERT OR IGNORE INTO team_intel (team_key, team_name, summary, injuries_json, headlines_json, xg_multiplier, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    tkey,
                    intel.get("team", tkey),
                    intel.get("summary", ""),
                    json.dumps(intel.get("injuries", []), ensure_ascii=False),
                    json.dumps(intel.get("headlines", []), ensure_ascii=False),
                    float(intel.get("xgMultiplier", 1.0)),
                    now,
                ),
            )
            migrated += 1

        for mid, lk in data.get("preMatchLocks", {}).items():
            pid = f"lock_{mid}"
            conn.execute(
                "INSERT OR IGNORE INTO predictions "
                "(id, match_id, match_name, prediction_kind, market_type, selection, model_prob, fair_odds, model_version, status, actual_result, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    pid,
                    mid,
                    lk.get("matchName", ""),
                    "PRE_MATCH_LOCK",
                    lk.get("market", "AI"),
                    lk.get("pick", ""),
                    float(lk.get("conf", 0)),
                    float(lk.get("odds", 0)) if lk.get("odds") else None,
                    "4.x-migrated",
                    lk.get("status", "PENDING"),
                    lk.get("actual", "Đang chờ kết quả"),
                    now,
                ),
            )
            migrated += 1

        for h in data.get("history", []):
            pid = h.get("id") or f"hist_{migrated}"
            legs = h.get("legs")
            kind = "PARLAY" if isinstance(legs, list) and legs else "SNIPER"
            conn.execute(
                "INSERT OR IGNORE INTO predictions "
                "(id, match_id, match_name, prediction_kind, market_type, selection, model_prob, fair_odds, model_version, legs_json, status, actual_result, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    pid,
                    h.get("matchId", ""),
                    h.get("match", ""),
                    kind,
                    h.get("market", "AI"),
                    h.get("pick", ""),
                    float(h.get("conf", 0)),
                    float(h.get("odds", 0)) if h.get("odds") else None,
                    "4.x-migrated",
                    json.dumps(legs, ensure_ascii=False) if legs else None,
                    h.get("status", "PENDING"),
                    h.get("actual", "Đang chờ kết quả"),
                    now,
                ),
            )
            migrated += 1

    LOGGER.info(f"Migrated {migrated} records from {json_path.name} to SQLite (backup: {backup_file.name})")
    return migrated
