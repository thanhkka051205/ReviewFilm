"""
PitchMind AI Pro V6.1 — Configuration Management
Supports ECO, BALANCED, and PERFORMANCE modes, localhost-only default CORS,
optional LAN PIN protection, and configurable Data Quality thresholds.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env", encoding="utf-8-sig")


def configured_key(name):
    if os.getenv("PITCHMIND_PUBLIC_ONLY") == "1":
        return ""
    value = os.getenv(name, "").strip().strip("\ufeff").strip()
    if value.lower().startswith(("x-auth-token:", "x-apisports-key:")):
        value = value.split(":", 1)[-1].strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    return value


BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
DATA_DIR = ROOT_DIR / "data"
DB_DIR = DATA_DIR / "database"
CACHE_DIR = DATA_DIR / "cache"
BACKUP_DIR = DATA_DIR / "backups"
LOGS_DIR = ROOT_DIR / "logs"

for d in (DB_DIR, CACHE_DIR, BACKUP_DIR, LOGS_DIR):
    d.mkdir(parents=True, exist_ok=True)


PERFORMANCE_PROFILES: Dict[str, Dict[str, int]] = {
    "ECO": {
        "max_concurrent_scrapes": 1,
        "live_open_interval_sec": 20,
        "live_list_interval_sec": 45,
        "schedule_interval_sec": 900,
        "cache_ttl_sec": 180,
    },
    "BALANCED": {
        "max_concurrent_scrapes": 2,
        "live_open_interval_sec": 15,
        "live_list_interval_sec": 30,
        "schedule_interval_sec": 600,
        "cache_ttl_sec": 90,
    },
    "PERFORMANCE": {
        "max_concurrent_scrapes": 4,
        "live_open_interval_sec": 10,
        "live_list_interval_sec": 20,
        "schedule_interval_sec": 300,
        "cache_ttl_sec": 45,
    },
}


@dataclass
class AppConfig:
    host: str = os.getenv("PITCHMIND_HOST", "127.0.0.1")
    port: int = int(os.getenv("PITCHMIND_PORT", "8000"))
    performance_mode: str = os.getenv("PITCHMIND_PERF_MODE", os.getenv("PITCHMIND_MODE", "BALANCED")).upper()
    timezone: str = os.getenv("PITCHMIND_TIMEZONE", os.getenv("PITCHMIND_TZ", "Asia/Ho_Chi_Minh"))
    lan_mode: bool = os.getenv("PITCHMIND_LAN_MODE", "false").lower() == "true"
    lan_pin: str = os.getenv("PITCHMIND_LAN_PIN", "")
    min_data_quality_score: int = min(100, max(70, int(os.getenv("PITCHMIND_MIN_QUALITY", "70"))))
    csv_max_hours: int = max(1, int(os.getenv("PITCHMIND_CSV_MAX_HOURS", "24")))
    api_max_hours: int = max(1, int(os.getenv("PITCHMIND_API_MAX_HOURS", "6")))
    leagues: str = os.getenv("PITCHMIND_LEAGUES", "39,140,78,135,61")
    football_data_api_key: str = configured_key("FOOTBALL_DATA_API_KEY")
    api_football_key: str = configured_key("API_FOOTBALL_KEY")
    odds_key: str = configured_key("THE_ODDS_API_KEY")
    live_poll_seconds: int = max(60, min(120, int(os.getenv("PITCHMIND_LIVE_POLL_SECONDS", "120"))))
    af_daily: int = max(1, int(os.getenv("PITCHMIND_AF_CALLS_PER_DAY", "90")))
    odds_daily: int = int(os.getenv("PITCHMIND_ODDS_CALLS_PER_DAY", "12"))
    db_path: Path = DB_DIR / "pitchmind.db"
    log_file: Path = LOGS_DIR / "pitchmind.log"
    allowed_origins: List[str] = field(
        default_factory=lambda: [
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ]
    )

    def profile(self) -> Dict[str, int]:
        return PERFORMANCE_PROFILES.get(self.performance_mode.upper(), PERFORMANCE_PROFILES["BALANCED"])


CONFIG = AppConfig()
