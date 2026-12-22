"""
PitchMind AI Pro V5.0 — Rotating File Logger + In-Memory Ring Buffer
"""

from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import Deque, Dict, List

from backend.config import CONFIG

_RING_LOGS: Deque[Dict[str, str]] = deque(maxlen=300)


class RingBufferHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
        msg = self.format(record)
        _RING_LOGS.appendleft(
            {
                "ts": ts,
                "level": record.levelname,
                "module": record.name,
                "message": msg,
            }
        )


def setup_logger(name: str = "pitchmind") -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)

    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    fh = RotatingFileHandler(str(CONFIG.log_file), maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    rh = RingBufferHandler()
    rh.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(rh)
    return logger


def get_recent_logs(limit: int = 100) -> List[Dict[str, str]]:
    return list(_RING_LOGS)[:limit]


def clear_ring_logs() -> None:
    _RING_LOGS.clear()


LOGGER = setup_logger("pitchmind")
