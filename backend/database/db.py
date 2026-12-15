"""
PitchMind AI Pro V5.0 — SQLite WAL Database Layer
Uses WAL mode, foreign keys, busy timeout, transactions, and immutable prediction snapshots.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator, Optional

from backend.config import BACKUP_DIR, CONFIG

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
PRAGMA busy_timeout=5000;

CREATE TABLE IF NOT EXISTS matches (
    id TEXT PRIMARY KEY,
    fingerprint TEXT,
    source TEXT NOT NULL,
    source_url TEXT,
    league TEXT NOT NULL,
    date_key TEXT NOT NULL,
    date_label TEXT,
    day_offset INTEGER DEFAULT 0,
    state TEXT NOT NULL,
    minute INTEGER DEFAULT 0,
    stoppage_minute INTEGER DEFAULT 0,
    display_stage TEXT,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    home_score INTEGER,
    away_score INTEGER,
    data_quality_score INTEGER DEFAULT 0,
    payload_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_matches_date ON matches(date_key);
CREATE INDEX IF NOT EXISTS idx_matches_state ON matches(state);

CREATE TABLE IF NOT EXISTS favorites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL DEFAULT 'TEAM', -- TEAM | LEAGUE | MATCH
    entity_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(entity_type, entity_name)
);

CREATE TABLE IF NOT EXISTS team_intel (
    team_key TEXT PRIMARY KEY,
    team_name TEXT NOT NULL,
    summary TEXT,
    injuries_json TEXT,
    headlines_json TEXT,
    xg_multiplier REAL DEFAULT 1.0,
    source TEXT DEFAULT 'Google News RSS',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS predictions (
    id TEXT PRIMARY KEY,
    match_id TEXT,
    match_name TEXT NOT NULL,
    prediction_kind TEXT NOT NULL, -- PRE_MATCH_LOCK | SNIPER | PARLAY | LIVE
    market_type TEXT NOT NULL,     -- 1X2 | OU_GOALS | BTTS | CORNERS | CARDS | PARLAY
    period TEXT DEFAULT 'FT',      -- FT | HT
    selection TEXT NOT NULL,
    threshold REAL,
    settlement_rule TEXT DEFAULT 'STANDARD',
    model_prob REAL,
    fair_odds REAL,
    market_odds REAL,
    data_quality_score INTEGER DEFAULT 0,
    model_version TEXT NOT NULL,
    source TEXT,
    legs_json TEXT,
    status TEXT NOT NULL DEFAULT 'PENDING', -- PENDING | WON | LOST | VOID | CANCELLED | UNVERIFIED
    actual_result TEXT DEFAULT 'Đang chờ kết quả',
    created_at TEXT NOT NULL,
    settled_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_predictions_status ON predictions(status);
CREATE INDEX IF NOT EXISTS idx_predictions_match ON predictions(match_id);

CREATE TABLE IF NOT EXISTS prediction_snapshots (
    prediction_id TEXT PRIMARY KEY,
    match_state TEXT,
    home_score INTEGER,
    away_score INTEGER,
    input_json TEXT NOT NULL,
    output_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(prediction_id) REFERENCES predictions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS elo_ratings (
    team_key TEXT PRIMARY KEY,
    team_name TEXT NOT NULL,
    rating REAL NOT NULL DEFAULT 1500.0,
    matches_played INTEGER NOT NULL DEFAULT 0,
    uncertainty REAL NOT NULL DEFAULT 120.0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS model_versions (
    version TEXT PRIMARY KEY,
    description TEXT,
    metrics_json TEXT,
    is_active INTEGER DEFAULT 0,
    trained_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    entity_id TEXT,
    detail TEXT,
    created_at TEXT NOT NULL
);
"""


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = db_path or CONFIG.db_path
    conn = sqlite3.connect(str(path), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_session(db_path: Optional[Path] = None) -> Generator[sqlite3.Connection, None, None]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[Path] = None) -> None:
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        now = datetime.now(timezone.utc).isoformat()
        conn.execute("UPDATE model_versions SET is_active=0 WHERE version!='6.1.0'")
        conn.execute(
            "INSERT OR IGNORE INTO model_versions (version, description, metrics_json, is_active, trained_at) VALUES (?, ?, ?, ?, ?)",
            (
                "6.1.0",
                "Dixon–Coles + tỷ lệ ghi và thủng lưới theo giải + odds đã loại biên",
                json.dumps({"status": "initialized"}),
                1,
                now,
            ),
        )


def backup_database(db_path: Optional[Path] = None) -> Path:
    src = db_path or CONFIG.db_path
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dst = BACKUP_DIR / f"pitchmind_{ts}.db"
    if not src.exists():
        raise FileNotFoundError(src)
    with db_session(src) as origin, db_session(dst) as target:
        origin.backup(target)
    return dst


def get_setting(key: str, default: str = "", db_path: Optional[Path] = None) -> str:
    with db_session(db_path) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str, db_path: Optional[Path] = None) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with db_session(db_path) as conn:
        conn.execute(
            "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (key, value, now),
        )
