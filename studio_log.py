"""Centralized timestamped logging to terminal, logs/studio.log, and active job buffer."""

from __future__ import annotations

from collections import deque
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
import sys
import re
import threading

_LOG_LOCK = threading.Lock()
_LOG_DIR = Path(__file__).resolve().parent / "logs"
_LOG_FILE = _LOG_DIR / "studio.log"
_RECENT_LOGS: deque[str] = deque(maxlen=400)
_JOB_SINK: ContextVar[object] = ContextVar("studio_log_sink", default=None)


def set_job_sink(sink):
    return _JOB_SINK.set(sink)


def reset_job_sink(token):
    _JOB_SINK.reset(token)


def log_event(stage: str, message: str, level: str = "INFO") -> str:
    ts = datetime.now().strftime("%H:%M:%S")
    clean_stage = (stage or "Studio").strip()
    clean_msg = str(message or "").strip()
    clean_msg = re.sub(
        r"(?i)([?&](?:key|api[_-]?key|token)=|bearer\s+|x-goog-api-key:\s*)[^\s&]+", r"\1***", clean_msg
    )
    clean_msg = re.sub(r"(?:AIza|AQ\.|sk-)[A-Za-z0-9_.-]{10,}", "***", clean_msg)
    line = f"[{ts}] [{level}] [{clean_stage}] {clean_msg}"
    with _LOG_LOCK:
        _RECENT_LOGS.append(line)
        try:
            _LOG_DIR.mkdir(parents=True, exist_ok=True)
            if _LOG_FILE.exists() and _LOG_FILE.stat().st_size > 2_000_000:
                backup = _LOG_DIR / "studio.prev.log"
                _LOG_FILE.replace(backup)
            with _LOG_FILE.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass
        try:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()
        except Exception:
            pass
    sink = _JOB_SINK.get()
    if sink is not None:
        try:
            sink(line)
        except Exception:
            pass
    return line


def recent_logs(limit: int = 200) -> list[str]:
    with _LOG_LOCK:
        items = list(_RECENT_LOGS)
    return items[-max(1, limit) :]
