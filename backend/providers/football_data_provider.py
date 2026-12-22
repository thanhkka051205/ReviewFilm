"""Optional football-data.org v4 schedule. This service is independent of API-Football."""

import time
from datetime import timedelta

import httpx

from backend.config import CONFIG
from backend.providers.base import ProviderHealth
from backend.providers.feeds import utcnow
from backend.providers.issues import FeedError, describe, provider_error

FOOTBALL_DATA_HEALTH = ProviderHealth(
    "football_data_org",
    "football-data.org",
    ["fixtures", "results"],
    status="READY" if CONFIG.football_data_api_key else "UNCONFIGURED",
    timeout_sec=10,
)
BASE = "https://api.football-data.org/v4"
_retry_after = 0


async def query(client, path, params):
    resp = await client.get(
        BASE + path,
        params=params,
        headers={"X-Auth-Token": CONFIG.football_data_api_key, "Accept": "application/json"},
    )
    if resp.status_code == 400:
        try:
            cause = provider_error(resp.json().get("message", ""))
        except (ValueError, AttributeError):
            cause = "Nguồn từ chối truy vấn."
        if "Khóa" in cause:
            raise FeedError("HTTP 400 · " + cause)
    resp.raise_for_status()
    rows = resp.json().get("matches")
    if not isinstance(rows, list):
        raise FeedError("Nguồn không trả danh sách trận.")
    return rows


async def fetch_official_matches():
    global _retry_after
    if not CONFIG.football_data_api_key:
        FOOTBALL_DATA_HEALTH.status = "UNCONFIGURED"
        return []
    if time.monotonic() < _retry_after:
        return []
    now = utcnow().date()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            try:
                rows = await query(
                    client,
                    "/matches",
                    {"dateFrom": now.isoformat(), "dateTo": (now + timedelta(days=7)).isoformat()},
                )
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code != 400:
                    raise
                # The single-date filter is an independent supported v4 request.
                rows = await query(client, "/matches", {"date": now.isoformat()})
                FOOTBALL_DATA_HEALTH.note(
                    "Nguồn từ chối khoảng ngày (HTTP 400). Đã chuyển sang lịch hôm nay."
                )
                return rows
            FOOTBALL_DATA_HEALTH.mark_success()
            return rows
    except Exception as exc:
        _retry_after = time.monotonic() + 600
        FOOTBALL_DATA_HEALTH.mark_failure(
            describe(exc) + ". Kiểm tra FOOTBALL_DATA_API_KEY của football-data.org. Thử lại sau 10 phút."
        )
        return []
