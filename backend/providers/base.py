"""
PitchMind AI Pro V5.0 — Data Provider Base & Circuit Breaker
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional


@dataclass
class ProviderHealth:
    provider_id: str
    provider_name: str
    supported_features: List[str]
    status: str = "READY"  # READY | OK | DEGRADED | DOWN | UNCONFIGURED
    last_success: Optional[str] = None
    last_error: Optional[str] = None
    consecutive_failures: int = 0
    timeout_sec: int = 25

    def mark_success(self) -> None:
        self.status = "OK"
        self.last_success = datetime.now(timezone.utc).isoformat()
        self.last_error = None
        self.consecutive_failures = 0

    def note(self, message):
        self.mark_success()
        self.status = "PARTIAL"
        self.last_error = message[:350]

    def mark_failure(self, err: str) -> None:
        self.consecutive_failures += 1
        self.last_error = err[:200]
        self.status = "DOWN" if self.consecutive_failures >= 3 else "DEGRADED"

    def to_dict(self) -> dict:
        return {
            "providerId": self.provider_id,
            "providerName": self.provider_name,
            "supportedFeatures": self.supported_features,
            "status": self.status,
            "lastSuccess": self.last_success,
            "lastError": self.last_error,
            "consecutiveFailures": self.consecutive_failures,
            "timeoutSec": self.timeout_sec,
        }
