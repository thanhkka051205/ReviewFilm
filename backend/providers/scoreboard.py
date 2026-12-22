"""Read pre-match observations from ESPN's public soccer scoreboard.
The HTTP response date is an observation time, never a bookmaker change time.
"""

import asyncio
import json
import re
import time
from datetime import timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from backend.core.identity import normalize_team_name
from backend.core.markets import instant, market
from backend.providers.base import ProviderHealth
from backend.providers.feeds import utcnow
from backend.providers.issues import FeedError, describe

SCOREBOARD_HEALTH = ProviderHealth(
    "espn_scoreboard", "ESPN • Bảng tỷ số", ["fixture_check", "1X2", "OU_GOALS"]
)
DIVS = {
    700: "E0",
    3914: "E1",
    3915: "E2",
    3916: "E3",
    3917: "EC",
    740: "SP1",
    3921: "SP2",
    720: "D1",
    3927: "D2",
    730: "I1",
    3931: "I2",
    710: "F1",
    3926: "F2",
    725: "N1",
    3901: "B1",
    715: "P1",
    3955: "G1",
    3946: "T1",
    735: "SC0",
    3940: "SC1",
    3941: "SC2",
    3942: "SC3",
}
ALIASES = {("SP1", "espanol"): "espanyol", ("SP1", "celta"): "celta vigo", ("P1", "sp braga"): "braga"}
URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/scoreboard?dates={}"
LEAGUE_CODES = dict(
    zip(
        DIVS.values(),
        "eng.1 eng.2 eng.3 eng.4 eng.5 esp.1 esp.2 ger.1 ger.2 ita.1 ita.2 fra.1 fra.2 ned.1 bel.1 por.1 gre.1 tur.1 sco.1 sco.2 sco.3 sco.4".split(),
    )
)
_cache = {}


def key(div, name):
    t = normalize_team_name(name)
    return ALIASES.get((div, t.canonical_name), t.canonical_name), t.category


def decimal(number):
    value = str(number).strip()
    if not re.fullmatch(r"[+-]?\d{3,6}", value):
        return None
    n = int(value)
    if abs(n) < 100:
        return None
    return 1 + n / 100 if n > 0 else 1 + 100 / (-n)


def parse_event(e, stamp):
    uid = re.fullmatch(r"s:600~l:(\d+)~e:(\d+)", e["uid"])
    if not uid or uid[2] != str(e["id"]) or int(uid[1]) not in DIVS or len(e["competitions"]) != 1:
        return None
    div = DIVS[int(uid[1])]
    c = e["competitions"][0]
    ko = instant(e.get("date"))
    if not ko or ko != instant(c.get("date")) or c.get("timeValid") is False or len(c["competitors"]) != 2:
        return None
    teams = {x["homeAway"]: x["team"] for x in c["competitors"]}
    names = {
        side: {key(div, t[k]) for k in ("displayName", "shortDisplayName", "name") if t.get(k)}
        for side, t in teams.items()
    }
    if not names.get("home") or not names.get("away") or names["home"] & names["away"]:
        return None
    return dict(
        division=div,
        time=ko,
        names=names,
        display={
            side: team.get("displayName") or team.get("name") or team.get("shortDisplayName")
            for side, team in teams.items()
        },
        eventId=e["id"],
        updatedAt=stamp,
        odds=c.get("odds") or [],
        scheduled=all(o["status"]["type"]["name"] == "STATUS_SCHEDULED" for o in (e, c)),
        liveStatus=c.get("status"),
        liveScores={x["homeAway"]: x.get("score") for x in c["competitors"]},
    )


def boards(ev, match_id):
    out = []
    for r in ev["odds"]:
        try:
            book = r["provider"]["name"]
            ml = r.get("moneyline") or {}
            amounts = {
                k.upper(): decimal(ml.get(k, {}).get("close", {}).get("odds"))
                for k in ("home", "draw", "away")
            }
            lines = [market("1X2", None, book, amounts, ev["updatedAt"], match_id)]
            total = r.get("total") or {}
            over = total.get("over", {}).get("close") or {}
            under = total.get("under", {}).get("close") or {}
            if (
                re.fullmatch(r"o[0-4]\.5", str(over.get("line")))
                and under.get("line") == "u" + over["line"][1:]
            ):
                line = float(over["line"][1:])
                if line == r.get("overUnder"):
                    lines.append(
                        market(
                            "OU_GOALS",
                            line,
                            book,
                            {"OVER": decimal(over.get("odds")), "UNDER": decimal(under.get("odds"))},
                            ev["updatedAt"],
                            match_id,
                        )
                    )
            for q in lines:
                if q:
                    out.append(dict(q, quoteSource="ESPN", eventId=ev["eventId"], timestampKind="observed"))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return out


def attach(m, events):
    div = m["division"]
    kickoff = instant(m["kickoffUtc"])
    pool = [
        e
        for e in events
        if e["division"] == div
        and abs((kickoff - e["time"]).total_seconds()) <= 12 * 3600
        and all(key(div, m[s]["name"]) in e["names"][s] for s in ("home", "away"))
    ]
    if not pool:
        return
    if len(pool) > 1 or not pool[0]["scheduled"]:
        m["scheduleConflict"] = True
        return
    if pool[0]["time"] != kickoff:
        if m.get("source") == "GitHub • openfootball":
            m["kickoffUtc"] = pool[0]["time"].isoformat()
        else:
            m["scheduleConflict"] = True
            return
    ev = pool[0]
    if m.get("source") == "GitHub • openfootball":
        m.pop("kickoffUnconfirmed", None)
        from backend.core.recovery import localize
        localize(m, utcnow())
    m["espnId"] = ev["eventId"]
    m["quotes"] = boards(ev, m["id"]) + m["quotes"]


def read_day(day, scope="all"):
    req = Request(
        URL.format(scope, day),
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "identity",
            "Referer": "https://www.espn.com/",
        },
    )
    with urlopen(req, timeout=10) as r:
        stamp = parsedate_to_datetime(r.headers["Date"]).astimezone(timezone.utc)
        age = int(r.headers.get("Age", 0))
        if age > 1200 or not -5 <= (utcnow() - stamp).total_seconds() <= 1200:
            raise FeedError("Mốc thời gian bảng tỷ số quá cũ hoặc máy tính sai giờ.")
        data = json.loads(r.read(7000000))
    out = []
    for item in data["events"]:
        try:
            row = parse_event(item, stamp.isoformat())
            if row:
                out.append(row)
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return out


async def load_board(times, fixtures=(), live=False):
    tz = ZoneInfo("America/New_York")

    def day_of(dt):
        return dt.astimezone(tz).strftime("%Y%m%d")

    days = {day_of(dt) for dt in times}
    if not days:
        return []
    failures = []
    fallback = False
    sem = asyncio.Semaphore(4)
    halted = False

    async def one(day, scope):
        nonlocal halted
        cached = _cache.get((day, scope))
        if cached and time.monotonic() - cached[0] < (90 if live else 240):
            return cached[1]
        async with sem:
            if halted:
                return []
            for attempt in range(2):
                try:
                    rows = await asyncio.to_thread(read_day, day, scope)
                    if rows:
                        _cache[day, scope] = (time.monotonic(), rows)
                    return rows
                except Exception as exc:
                    code = exc.code if isinstance(exc, HTTPError) else None
                    if code in (401, 403, 429):
                        halted = True
                    if not attempt and not halted and code not in (400, 404):
                        await asyncio.sleep(0.45)
                        continue
                    failures.append(describe(exc))
                    # Only a still-valid board may be reused. Preserve its original timestamp.
                    if cached:
                        return [
                            r
                            for r in cached[1]
                            if 0 <= (utcnow() - instant(r["updatedAt"])).total_seconds() <= 1200
                        ]
                    return []

    main = await asyncio.gather(*(one(day, "all") for day in sorted(days)))
    events = {e["eventId"]: e for rows in main for e in rows}
    missing = set()
    for r in fixtures:
        div = r["division"]
        if div in LEAGUE_CODES and not any(
            e["division"] == div
            and e["time"] == r["time"]
            and all(key(div, r[side]) in e["names"][side] for side in ("home", "away"))
            and (not e["scheduled"] or boards(e, r["id"]))
            for e in events.values()
        ):
            missing.add((day_of(r["time"]), LEAGUE_CODES[div]))
    if missing and not halted:
        groups = await asyncio.gather(*(one(day, scope) for day, scope in sorted(missing)))
        for group in groups:
            for e in group:
                old = events.get(e["eventId"])
                if not old or (old["scheduled"] and (not e["scheduled"] or not boards(old, "check"))):
                    events[e["eventId"]] = e
                    fallback = True
    if failures:
        msg = " • ".join(dict.fromkeys(failures))
        if events:
            SCOREBOARD_HEALTH.note(
                msg + (" · Đã bổ sung theo giải." if fallback else " · Chỉ dùng dữ liệu còn hạn.")
            )
        else:
            SCOREBOARD_HEALTH.mark_failure(msg)
    elif events:
        SCOREBOARD_HEALTH.mark_success()
    else:
        SCOREBOARD_HEALTH.note("Chưa có trận phù hợp trên bảng tỷ số.")
    return list(events.values())
