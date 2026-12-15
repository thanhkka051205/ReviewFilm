"""
PitchMind AI Pro V5.0 — Flashscore + AiScore Provider with Managed Browser Pool
- Zero fake data: missing xG, form, formation, referee, marketOdds are returned as None (MISSING)
- Reuses a single Chromium instance with semaphore concurrency limit and clean shutdown
"""

from __future__ import annotations

import asyncio
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from backend.config import CONFIG
from backend.core.data_quality import DataStatus
from backend.core.identity import build_match_fingerprint
from backend.core.state_machine import (
    TERMINAL_NON_PLAYED_STATES,
    parse_match_stage,
)
from backend.monitoring.logger import LOGGER
from backend.providers.base import ProviderHealth

FLASHSCORE_LIVE_URL = "https://www.flashscore.vn/live/"
FLASHSCORE_HOME_URL = "https://www.flashscore.vn/"
AISCORE_URL = "https://www.aiscore.com/"

FLASHSCORE_HEALTH = ProviderHealth(
    provider_id="flashscore_vn",
    provider_name="Flashscore.vn Live & Schedule",
    supported_features=["live_scores", "schedule_7d", "match_stats", "h2h", "lineups"],
    timeout_sec=35,
)
AISCORE_HEALTH = ProviderHealth(
    provider_id="aiscore_com",
    provider_name="AiScore • Lịch và tỷ số",
    supported_features=["live_scores", "schedule_today"],
    timeout_sec=30,
)

_PW = None
_BROWSER = None
_POOL_LOCK = asyncio.Lock()
_SCRAPE_SEM = asyncio.Semaphore(2)

VN_WEEKDAYS = {
    0: "Thứ Hai",
    1: "Thứ Ba",
    2: "Thứ Tư",
    3: "Thứ Năm",
    4: "Thứ Sáu",
    5: "Thứ Bảy",
    6: "Chủ Nhật",
}


def _vn_date_label(dt: datetime, offset: int) -> str:
    if offset == 0:
        return "Hôm nay"
    if offset == 1:
        return "Ngày mai"
    return f"{VN_WEEKDAYS.get(dt.weekday(), '')}, {dt.day} tháng {dt.month}, {dt.year}"


def _short_name(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9 ]", "", name).strip()
    parts = clean.split()
    if len(parts) >= 2:
        return (parts[0][:2] + parts[1][:1]).upper()
    return (clean[:3] or "TEA").upper()


async def get_browser():
    global _PW, _BROWSER
    async with _POOL_LOCK:
        if _BROWSER is None or not _BROWSER.is_connected():
            from playwright.async_api import async_playwright

            if _PW is None:
                _PW = await async_playwright().start()
            try:
                _BROWSER = await _PW.chromium.launch(headless=True)
            except Exception:
                if sys.platform == "win32":
                    for channel in ("msedge", "chrome"):
                        try:
                            _BROWSER = await _PW.chromium.launch(channel=channel, headless=True)
                            return _BROWSER
                        except Exception:
                            continue
                await _PW.stop()
                _PW = None
                raise
        return _BROWSER


async def close_browser_pool() -> None:
    global _PW, _BROWSER
    async with _POOL_LOCK:
        try:
            if _BROWSER is not None:
                await _BROWSER.close()
        except Exception:
            pass
        try:
            if _PW is not None:
                await _PW.stop()
        except Exception:
            pass
        _BROWSER = None
        _PW = None


def browser_pool_status() -> Dict[str, Any]:
    return {"connected": bool(_BROWSER is not None and _BROWSER.is_connected())}


async def _auto_scroll(page, steps: int = 3) -> None:
    for _ in range(steps):
        await page.evaluate("window.scrollBy(0, window.innerHeight * 1.8)")
        await page.wait_for_timeout(300)
    await page.evaluate("window.scrollTo(0, 0)")


async def _extract_flashscore(page, max_limit: int) -> List[Dict[str, Any]]:
    return await page.evaluate(
        """(maxLimit) => {
            const results = [];
            let currentLeague = "Bóng đá Trực tuyến";
            const nodes = document.querySelectorAll(".headerLeague__wrapper, .event__match");
            for (const node of nodes) {
                if (node.classList.contains("headerLeague__wrapper")) {
                    const titleEl = node.querySelector(".headerLeague__title-text, .event__title--name");
                    const catEl = node.querySelector(".headerLeague__category-text, .event__title--type");
                    const cat = catEl ? catEl.innerText.trim() : "";
                    const title = titleEl ? titleEl.innerText.trim() : "";
                    if (title) currentLeague = cat ? `${cat}: ${title}` : title;
                } else if (node.classList.contains("event__match")) {
                    if (results.length >= maxLimit) break;
                    const rawId = node.getAttribute("id") || "";
                    const id = rawId.replace("g_1_", "");
                    const homeEl = node.querySelector(".event__homeParticipant");
                    const awayEl = node.querySelector(".event__awayParticipant");
                    const stageEl = node.querySelector(".event__stage--block, .event__stage");
                    const timeEl = node.querySelector(".event__time");
                    const hsEl = node.querySelector(".event__score--home");
                    const asEl = node.querySelector(".event__score--away");
                    const home = homeEl ? homeEl.innerText.trim().split("\\n")[0] : "";
                    const away = awayEl ? awayEl.innerText.trim().split("\\n")[0] : "";
                    const stageTxt = stageEl ? stageEl.innerText.trim() : "";
                    const timeTxt = timeEl ? timeEl.innerText.trim() : "";
                    const stage = stageTxt || timeTxt;
                    const hs = hsEl ? hsEl.innerText.trim() : "";
                    const as_ = asEl ? asEl.innerText.trim() : "";
                    if (id && home && away) {
                        results.push({ id, source: "Flashscore.vn", league: currentLeague, home, away, stage, hs, as_ });
                    }
                }
            }
            return results;
        }""",
        max_limit,
    )


async def _extract_aiscore(page, max_limit: int) -> List[Dict[str, Any]]:
    # Only read visible public rows, with an unambiguous match URL and team order.
    return await page.evaluate(
        r"""limit=>{
      const result=[], ids=new Set();
      const first=(node,sel)=> (node?.querySelector(sel)?.innerText||"").trim().split("\n")[0];
      for(const link of document.querySelectorAll('a[href*="/match-"]')) {
        if (result.length>=limit) break;
        const url=new URL(link.href,location.href);
        const id=url.pathname.match(/\/match-[^/]+\/([a-zA-Z0-9]{6,32})(?:\/|$)/);
        if(!id||ids.has(id[1])||!["www.aiscore.com","aiscore.com"].includes(url.hostname))continue;
        const row=link.closest('.match-container,.match-item,.matchItem,[class*="match-item"]')||link;
        if (!row.getClientRects().length)continue;
        const home=first(row,'.home-name,.homeName,.home .name,[class*="home"] [class*="name"],[class*="homeTeam"]');
        const away=first(row,'.away-name,.awayName,.away .name,[class*="away"] [class*="name"],[class*="awayTeam"]');
        const stage=first(row,'.match-status,.status,.matchTime,[class*="status"],.time');
        if(!home||!away||home===away||!stage)continue;
        const hs=first(row,'.home-score,[class*="homeScore"]'), as_=first(row,'.away-score,[class*="awayScore"]');
        const league=first(row.closest('[class*="league"],[class*="competition"]'),'.league-name,.leagueName,.title')||"AiScore";
        ids.add(id[1]);
        result.push({id:"as_"+id[1],source:"AiScore.com",home,away,stage,hs,as_,league,aiscoreUrl:url.origin+url.pathname});
      }
      return result;
    }""",
        max_limit,
    )


async def read_aiscore(page, limit):
    response = await page.goto(AISCORE_URL, wait_until="domcontentloaded", timeout=18000)
    if response and response.status >= 400:
        raise ValueError(f"AiScore trả HTTP {response.status}. Không đọc được lịch công khai.")
    title = (await page.title()).lower()
    if "just a moment" in title or "access denied" in title:
        raise ValueError("AiScore yêu cầu xác minh trên trang web.")
    await page.wait_for_timeout(1800)
    await _auto_scroll(page, steps=2)
    rows = await _extract_aiscore(page, limit)
    today = datetime.now(ZoneInfo(CONFIG.timezone)).date().isoformat()
    matches = []
    for item in rows:
        m = _build_truthful_match(item, False, today, "Hôm nay", 0)
        if m:
            matches.append(m)
    if not matches:
        raise ValueError("AiScore không trả dòng trận đọc được. Có thể trang đã đổi giao diện.")
    AISCORE_HEALTH.mark_success()
    return matches


async def aiscore_today(limit=600):
    try:
        async with _SCRAPE_SEM:
            browser = await get_browser()
            context = await browser.new_context(
                timezone_id=CONFIG.timezone, viewport={"width": 1440, "height": 900}
            )
            try:
                page = await context.new_page()
                return await read_aiscore(page, limit)
            finally:
                await context.close()
    except ValueError as exc:
        AISCORE_HEALTH.mark_failure(str(exc))
    except Exception as exc:
        if "executable doesn't exist" in str(exc).lower():
            AISCORE_HEALTH.mark_failure("Thiếu trình duyệt Chromium. Chạy REPAIR.bat để cài lại.")
        else:
            AISCORE_HEALTH.mark_failure(
                "Không mở được AiScore. Kiểm tra kết nối hoặc truy cập website trực tiếp."
            )
    return []


def _build_truthful_match(
    item: Dict[str, Any],
    force_live: bool,
    date_key: str,
    date_label: str,
    day_offset: int,
) -> Optional[Dict[str, Any]]:
    parsed = parse_match_stage(item.get("stage", ""), force_live=force_live)
    if parsed.state in TERMINAL_NON_PLAYED_STATES:
        return None

    hs_s = str(item.get("hs", "")).strip()
    as_s = str(item.get("as_", "")).strip()
    hs = int(hs_s) if re.fullmatch(r"\d+", hs_s) else None
    as_ = int(as_s) if re.fullmatch(r"\d+", as_s) else None
    now_utc = datetime.now(timezone.utc).isoformat()
    mid = item["id"]
    src_url = item.get("aiscoreUrl") or f"https://www.flashscore.vn/tran-dau/{mid}/"

    result = {
        "id": mid,
        "fingerprint": build_match_fingerprint(item["home"], item["away"], date_key, item["league"]),
        "source": item.get("source", "Flashscore.vn"),
        "url": src_url,
        "league": item["league"],
        "dateKey": date_key,
        "dateLabel": date_label,
        "dayOffset": day_offset,
        "isToday": day_offset == 0,
        "state": parsed.state.value,
        "isLive": parsed.is_live,
        "minute": parsed.minute,
        "stoppageMinute": parsed.stoppage_minute,
        "displayStage": parsed.display_label,
        "homeScore": hs,
        "awayScore": as_,
        "marketOdds": None,  # Null unless explicitly observed from verified source
        "home": {
            "name": item["home"],
            "short": _short_name(item["home"]),
            "formation": None,
            "xgFor": None,
            "xgStatus": DataStatus.MISSING.value,
            "cornersFor": None,
            "cardsAvg": None,
            "form": None,
            "injuries": [],
            "xgMultiplier": 1.0,
            "intelSummary": None,
            "intelHeadlines": [],
            "intelUpdatedAt": None,
        },
        "away": {
            "name": item["away"],
            "short": _short_name(item["away"]),
            "formation": None,
            "xgFor": None,
            "xgStatus": DataStatus.MISSING.value,
            "cornersFor": None,
            "cardsAvg": None,
            "form": None,
            "injuries": [],
            "xgMultiplier": 1.0,
            "intelSummary": None,
            "intelHeadlines": [],
            "intelUpdatedAt": None,
        },
        "liveStats": {
            "synced": False,
            "possessionHome": None,
            "possessionAway": None,
            "homeShots": None,
            "awayShots": None,
            "homeOnTarget": None,
            "awayOnTarget": None,
            "cornersHome": None,
            "cornersAway": None,
            "corners": None,
            "cardsHome": None,
            "cardsAway": None,
            "cards": None,
        },
        "h2h": {"summary": None, "avgGoals": None, "status": DataStatus.MISSING.value},
        "deepSynced": False,
        "fetchedAt": now_utc,
    }
    # Only use the date/time actually shown on the dated schedule, in browser timezone.
    # A live minute is not a kickoff time. The live-list context cannot turn a clock into live.
    if parsed.state.value in ("SCHEDULED", "LINEUPS_AVAILABLE") and re.fullmatch(r"\d{1,2}:\d{2}", str(item.get("stage", "")).strip()):
        try:
            local = datetime.strptime(date_key + " " + str(item["stage"]).strip(), "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(CONFIG.timezone))
            result["kickoffUtc"] = local.astimezone(timezone.utc).isoformat()
            result["kickoffSource"] = "observed-local-clock"
        except ValueError:
            pass
    return result


async def scrape_matches_online(
    limit: int = 500,
    live_only_fast: bool = False,
    days_ahead: int = 7,
) -> List[Dict[str, Any]]:
    seen_ids = set()
    seen_fps = set()
    matches: List[Dict[str, Any]] = []
    now_local = datetime.now(ZoneInfo(CONFIG.timezone))
    today_key = now_local.strftime("%Y-%m-%d")

    async with _SCRAPE_SEM:
        browser = await get_browser()
        context = await browser.new_context(
            timezone_id=CONFIG.timezone,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1440, "height": 900},
        )
        page = await context.new_page()
        try:
            await page.goto(FLASHSCORE_LIVE_URL, wait_until="domcontentloaded", timeout=35000)
            await page.wait_for_timeout(1800)
            await _auto_scroll(page, steps=3)
            for item in await _extract_flashscore(page, limit):
                m = _build_truthful_match(item, True, today_key, "Hôm nay", 0)
                if m and m["id"] not in seen_ids and m["fingerprint"] not in seen_fps:
                    seen_ids.add(m["id"])
                    seen_fps.add(m["fingerprint"])
                    matches.append(m)

            if not live_only_fast and len(matches) < limit:
                await page.goto(FLASHSCORE_HOME_URL, wait_until="domcontentloaded", timeout=35000)
                await page.wait_for_timeout(1800)
                await _auto_scroll(page, steps=4)
                for item in await _extract_flashscore(page, limit - len(matches)):
                    m = _build_truthful_match(item, False, today_key, "Hôm nay", 0)
                    if m and m["id"] not in seen_ids and m["fingerprint"] not in seen_fps:
                        seen_ids.add(m["id"])
                        seen_fps.add(m["fingerprint"])
                        matches.append(m)

                for offset in range(1, max(1, days_ahead)):
                    if len(matches) >= limit:
                        break
                    next_btn = await page.query_selector(
                        "[data-day-picker-arrow='next'], .calendar__direction--tomorrow"
                    )
                    if not next_btn:
                        break
                    await next_btn.click()
                    await page.wait_for_timeout(1400)
                    await _auto_scroll(page, steps=2)
                    dt = now_local + timedelta(days=offset)
                    dk = dt.strftime("%Y-%m-%d")
                    dl = _vn_date_label(dt, offset)
                    for item in await _extract_flashscore(page, limit - len(matches)):
                        m = _build_truthful_match(item, False, dk, dl, offset)
                        if m and m["id"] not in seen_ids and m["fingerprint"] not in seen_fps:
                            seen_ids.add(m["id"])
                            seen_fps.add(m["fingerprint"])
                            matches.append(m)
            if not matches:
                raise ValueError("Không có dữ liệu Flashscore.")
            FLASHSCORE_HEALTH.mark_success()
        except Exception as e:
            FLASHSCORE_HEALTH.mark_failure(str(e))
            LOGGER.warning(f"Flashscore scrape failed: {e}")
            raise
        finally:
            await context.close()
    return matches


async def scrape_match_details_online(match_id: str, include_h2h: bool = True) -> Dict[str, Any]:
    clean_id = match_id.replace("as_", "")
    url_stats_vn = f"https://www.flashscore.vn/tran-dau/{clean_id}/#/tom-tat-tran-dau/thong-ke-tran-dau/0"
    url_stats_en = f"https://www.flashscore.com/match/{clean_id}/#/match-summary/match-statistics/0"
    url_h2h = f"https://www.flashscore.vn/tran-dau/{clean_id}/#/h2h/overall"
    url_lineups = f"https://www.flashscore.vn/tran-dau/{clean_id}/#/tom-tat-tran-dau/doi-hinh"

    details: Dict[str, Any] = {
        "liveStats": {
            "synced": False,
            "possessionHome": None,
            "possessionAway": None,
            "homeShots": None,
            "awayShots": None,
            "homeOnTarget": None,
            "awayOnTarget": None,
            "cornersHome": None,
            "cornersAway": None,
            "corners": None,
            "cardsHome": None,
            "cardsAway": None,
            "cards": None,
        },
        "h2h_summary": None,
        "h2h_avg_goals": None,
        "home_formation": None,
        "away_formation": None,
        "home_form": None,
        "away_form": None,
        "quotes": [],
    }

    async with _SCRAPE_SEM:
        browser = await get_browser()
        context = await browser.new_context(
            timezone_id=CONFIG.timezone,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0 Safari/537.36",
        )
        page = await context.new_page()
        try:

            async def _read_stats(u: str) -> List[str]:
                await page.goto(u, wait_until="domcontentloaded", timeout=22000)
                await page.wait_for_timeout(1600)
                return await page.evaluate(
                    """() => {
                        const rows = [];
                        document.querySelectorAll("[data-testid='wcl-statistics'], [data-testid*='statistics'], .stat__row, [class*='wcl-row']").forEach(el => {
                            const t = (el.innerText || "").replace(/\\n+/g, " | ").trim();
                            if (t && t.length < 120) rows.push(t);
                        });
                        return rows;
                    }"""
                )

            rows = await _read_stats(url_stats_vn)
            if not rows:
                rows = await _read_stats(url_stats_en)

            for row in rows:
                low = row.lower()
                nums = [int(n) for n in re.findall(r"\d+", row)]
                if len(nums) >= 2:
                    hv, av = nums[0], nums[-1]
                    if "kiểm soát" in low or "possession" in low:
                        details["liveStats"]["possessionHome"], details["liveStats"]["possessionAway"] = (
                            hv,
                            av,
                        )
                    elif "trúng đích" in low or "shots on goal" in low or "on target" in low:
                        details["liveStats"]["homeOnTarget"], details["liveStats"]["awayOnTarget"] = hv, av
                    elif "tổng số cú sút" in low or "goal attempts" in low or "total shots" in low:
                        details["liveStats"]["homeShots"], details["liveStats"]["awayShots"] = hv, av
                    elif "phạt góc" in low or "corner" in low:
                        details["liveStats"]["cornersHome"], details["liveStats"]["cornersAway"] = hv, av
                        details["liveStats"]["corners"] = hv + av
                    elif "thẻ vàng" in low or "yellow card" in low:
                        details["liveStats"]["cardsHome"], details["liveStats"]["cardsAway"] = hv, av
                        details["liveStats"]["cards"] = hv + av

            details["liveStats"]["synced"] = any(
                v is not None for k, v in details["liveStats"].items() if k != "synced"
            )
            if include_h2h:
                await page.goto(url_h2h, wait_until="domcontentloaded", timeout=20000)
                await page.wait_for_timeout(1200)
                h2h_data = await page.evaluate(
                    """() => {
                        const scores = [];
                        document.querySelectorAll(".h2h__section")[2]?.querySelectorAll(".h2h__result").forEach(el => scores.push(el.innerText.trim()));
                        const forms = [];
                        document.querySelectorAll(".h2h__section").forEach(sec => {
                            const badges = [];
                            sec.querySelectorAll("[class*='formIcon']").forEach(b => badges.push(b.innerText.trim()));
                            if (badges.length) forms.push(badges.slice(0, 5));
                        });
                        return { scores: scores.slice(0, 10), forms };
                    }"""
                )
                if h2h_data.get("scores"):
                    goals = []
                    for sc in h2h_data["scores"]:
                        nums = [int(x) for x in re.findall(r"\d+", sc)]
                        if len(nums) >= 2:
                            goals.append(nums[0] + nums[1])
                    if goals:
                        details["h2h_avg_goals"] = round(sum(goals) / len(goals), 2)
                    details["h2h_summary"] = f"H2H {len(h2h_data['scores'])} trận: " + ", ".join(
                        h2h_data["scores"][:5]
                    )

                if len(h2h_data.get("forms", [])) >= 2:
                    map_f = {"T": "W", "H": "D", "B": "L", "W": "W", "D": "D", "L": "L"}
                    details["home_form"] = [
                        map_f[x.upper()] for x in reversed(h2h_data["forms"][0][:5]) if x.upper() in map_f
                    ]
                    details["away_form"] = [
                        map_f[x.upper()] for x in reversed(h2h_data["forms"][1][:5]) if x.upper() in map_f
                    ]

                await page.goto(url_lineups, wait_until="domcontentloaded", timeout=18000)
                await page.wait_for_timeout(1000)
                formations = await page.evaluate(
                    """() => {
                        const f = [];
                        document.querySelectorAll(".lf__formation, [data-testid='wcl-lineupsFormation']").forEach(el => {
                            const t = el.innerText.trim();
                            if (/\\d-\\d/.test(t)) f.push(t);
                        });
                        return f;
                    }"""
                )
                if len(formations) >= 2:
                    details["home_formation"] = formations[0]
                    details["away_formation"] = formations[1]

            # Extract real 1X2 bookmaker odds from Flashscore odds-comparison tab
            try:
                from backend.core.markets import market as build_market
                odds_urls = [
                    f"https://www.flashscore.vn/tran-dau/{clean_id}/#/so-sanh-ty-le/ty-le-1x2/ca-tran",
                    f"https://www.flashscore.com/match/{clean_id}/#/odds-comparison/1x2-odds/full-time",
                ]
                for ourl in odds_urls:
                    await page.goto(ourl, wait_until="domcontentloaded", timeout=18000)
                    await page.wait_for_timeout(1400)
                    raw_odds = await page.evaluate(
                        """() => {
                            const out = [];
                            document.querySelectorAll(".ui-table__row, [class*='oddsRow']").forEach(row => {
                                const bookEl = row.querySelector("a.prematchLink, img[title], [class*='bookmaker']");
                                const book = bookEl ? (bookEl.getAttribute("title") || bookEl.innerText || "").trim() : "";
                                const vals = Array.from(row.querySelectorAll("a.oddsCell__odd, [class*='oddsCell'] span, [class*='odd']"))
                                    .map(el => parseFloat((el.innerText || "").trim()))
                                    .filter(n => Number.isFinite(n) && n > 1.0 && n < 1000);
                                if (book && vals.length >= 3) {
                                    out.push({ book, home: vals[0], draw: vals[1], away: vals[2] });
                                }
                            });
                            return out.slice(0, 10);
                        }"""
                    )
                    if raw_odds:
                        now_iso = datetime.now(timezone.utc).isoformat()
                        for ro in raw_odds:
                            q = build_market(
                                "1X2",
                                None,
                                ro["book"],
                                {"HOME": ro["home"], "DRAW": ro["draw"], "AWAY": ro["away"]},
                                now_iso,
                                match_id,
                            )
                            if q:
                                details["quotes"].append(
                                    dict(q, quoteSource="Flashscore.vn", timestampKind="observed")
                                )
                        break
            except Exception as oe:
                LOGGER.debug(f"Flashscore odds scrape skipped for {match_id}: {oe}")
        except Exception as e:
            LOGGER.warning(f"Deep scrape failed for {match_id}: {e}")
        finally:
            await context.close()
    return details
