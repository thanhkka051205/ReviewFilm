"""
PitchMind AI Pro V5.0 — Google News RSS Team Injury & Situation Provider
Zero fake injuries: if no news is found, returns empty list + explicit note.
"""

from __future__ import annotations

import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx

from backend.providers.base import ProviderHealth

GOOGLE_NEWS_HEALTH = ProviderHealth(
    provider_id="google_news_rss",
    provider_name="Google News RSS (VN + EN)",
    supported_features=["injuries", "suspensions", "team_news"],
    timeout_sec=12,
)


async def fetch_team_google_intel(team_name: str) -> Dict[str, Any]:
    headlines: List[Dict[str, str]] = []
    injuries: List[Dict[str, str]] = []
    xg_multiplier = 1.0

    queries = [
        (f"{team_name} injury news lineup", "en-US", "US", "US:en"),
        (f"{team_name} chấn thương đội hình", "vi", "VN", "VN:vi"),
    ]
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0 Safari/537.36"}

    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            for q, hl, gl, ceid in queries:
                url = f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl={hl}&gl={gl}&ceid={ceid}"
                resp = await client.get(url, headers=headers)
                if resp.status_code != 200:
                    continue
                root = ET.fromstring(resp.text)
                for item in root.findall(".//item")[:4]:
                    title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    pub_date = (item.findtext("pubDate") or "").strip()
                    source_el = item.find("source")
                    source = (
                        source_el.text.strip() if source_el is not None and source_el.text else "Google News"
                    )
                    if not title:
                        continue
                    tl = title.lower()
                    tag = "Tin tức"
                    if any(
                        k in tl
                        for k in [
                            "injur",
                            "chấn thương",
                            "ruled out",
                            "miss",
                            "vắng",
                            "sidelined",
                            "suspend",
                            "treo giò",
                        ]
                    ):
                        tag = "Cảnh báo vắng mặt"

                    elif any(k in tl for k in ["return", "trở lại", "fit", "boost", "bình phục"]):
                        tag = "Tin tích cực"

                    headlines.append(
                        {"title": title, "source": source, "pubDate": pub_date[:16], "link": link, "tag": tag}
                    )
        if headlines:
            GOOGLE_NEWS_HEALTH.mark_success()
        else:
            GOOGLE_NEWS_HEALTH.mark_failure("Không nhận được tin.")
    except Exception as e:
        GOOGLE_NEWS_HEALTH.mark_failure(str(e))

    xg_multiplier = round(max(0.85, min(1.05, xg_multiplier)), 3)
    summary = (
        f"Phát hiện {len(injuries)} tin chấn thương/treo giò từ Google News."
        if injuries
        else (
            f"Đã quét {len(headlines)} tin mới từ Google News."
            if headlines
            else "Chưa tìm thấy tin chấn thương (không đồng nghĩa đội hình đủ 100%)."
        )
    )
    return {
        "team": team_name,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "headlines": headlines[:6],
        "injuries": injuries[:4],
        "xgMultiplier": xg_multiplier,
        "summary": summary,
    }
