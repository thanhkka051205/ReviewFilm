"""The Odds API v4. Request one 1X2 market for one region on missing fixtures only."""

import time
from datetime import datetime, timezone

import httpx

from backend.config import CONFIG
from backend.core.markets import inspect_odds, instant, market
from backend.database.db import db_session
from backend.providers.base import ProviderHealth
from backend.providers.issues import FeedError, describe
from backend.providers.scoreboard import key

ODDS_HEALTH = ProviderHealth(
    "the_odds_api", "The Odds API • 1X2", ["1X2"], status="READY" if CONFIG.odds_key else "UNCONFIGURED"
)
SPORTS = {
    "E0": "epl",
    "E1": "efl_champ",
    "E2": "england_league1",
    "E3": "england_league2",
    "D1": "germany_bundesliga",
    "D2": "germany_bundesliga2",
    "F1": "france_ligue_one",
    "F2": "france_ligue_two",
    "I1": "italy_serie_a",
    "I2": "italy_serie_b",
    "SP1": "spain_la_liga",
    "SP2": "spain_segunda_division",
    "N1": "netherlands_eredivisie",
    "P1": "portugal_primeira_liga",
    "G1": "greece_super_league",
    "SC0": "spl",
    "T1": "turkey_super_league",
}
DIVISION = {"OL_BL1": "D1", 39: "E0", 140: "SP1", 78: "D1", 135: "I1", 61: "F1"}
ALIASES = {
    ("E0", "hull city"): "hull",
    ("E0", "leicester city"): "leicester",
    ("E0", "newcastle united"): "newcastle",
    ("E0", "nottingham forest"): "nott m forest",
    ("E0", "west ham united"): "west ham",
    ("E0", "brighton and hove albion"): "brighton",
    ("E0", "wolverhampton wanderers"): "wolves",
    ("E0", "leeds united"): "leeds",
    ("E0", "ipswich town"): "ipswich",
    ("SP1", "rcd espanyol"): "espanyol",
    ("SP1", "rc celta de vigo"): "celta vigo",
    ("P1", "sporting braga"): "braga",
    ("P1", "sl benfica"): "benfica",
    ("T1", "gaziantep futbol kulubu"): "gaziantep",
}
_cache = {}
_pause = 0


def div_of(m):
    from backend.core.recovery import division
    return division(m) or DIVISION.get(m.get("division"), m.get("division"))


def team(div, name):
    n, category = key(div, name)
    return ALIASES.get((div, n), n), category


def parse_markets(m, events, now):
    div = div_of(m)
    ko = instant(m.get("kickoffUtc"))
    if div not in SPORTS or not ko or ko <= now:
        return []
    hits = [
        r
        for r in events
        if isinstance(r, dict)
        and r.get("id")
        and r.get("sport_key") == "soccer_" + SPORTS[div]
        and instant(r.get("commence_time")) == ko
        and all(
            isinstance(r.get(s + "_team"), str) and team(div, r[s + "_team"]) == team(div, m[s]["name"])
            for s in ("home", "away")
        )
    ]
    if len(hits) != 1:
        return []
    r = hits[0]
    selections = {r["home_team"]: "HOME", r["away_team"]: "AWAY", "Draw": "DRAW"}
    out = []
    for book in r.get("bookmakers") or []:
        if not isinstance(book, dict) or not isinstance(book.get("title"), str):
            continue
        for line in book.get("markets") or []:
            if not isinstance(line, dict) or line.get("key") != "h2h":
                continue
            ts = instant(line.get("last_update") or book.get("last_update"))
            if not ts or not 0 <= (now - ts).total_seconds() <= 3600:
                continue
            raw = line.get("outcomes") or []
            if len(raw) != 3:
                continue
            amounts = {
                selections[o["name"]]: o.get("price")
                for o in raw
                if isinstance(o, dict) and o.get("name") in selections
            }
            q = market("1X2", None, book["title"], amounts, ts.isoformat(), m["id"])
            if q:
                out.append(dict(q, quoteSource="The Odds API", eventId=r["id"], timestampKind="updated"))
    return out


def reserve_call(now):
    # Keep the local cap across restarts. No key or remote URL is stored.
    name = "odds_api_calls_" + now.date().isoformat()
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT value FROM settings WHERE key=?", (name,)).fetchone()
        count = int(row["value"]) if row else 0
        if count >= CONFIG.odds_daily:
            return False
        conn.execute(
            "INSERT OR REPLACE INTO settings(key,value,updated_at) VALUES(?,?,?)",
            (name, str(count + 1), now.isoformat()),
        )
    return True


async def read_sport(client, div, now):
    global _pause
    cached = _cache.get(div)
    if cached and time.monotonic() - cached[0] < 1800:
        return cached[1]
    if time.monotonic() < _pause:
        raise FeedError("Đang tạm dừng sau phản hồi hạn mức hoặc xác thực.")
    if not reserve_call(now):
        raise FeedError("Đã đạt giới hạn yêu cầu trong ngày do ứng dụng đặt.")
    sport = "soccer_" + SPORTS[div]
    res = await client.get(
        f"https://api.the-odds-api.com/v4/sports/{sport}/odds/",
        params={"apiKey": CONFIG.odds_key, "regions": "eu", "markets": "h2h", "oddsFormat": "decimal"},
    )
    if res.status_code in (401, 403, 429):
        _pause = time.monotonic() + 1800
    res.raise_for_status()
    rows = res.json()
    if not isinstance(rows, list):
        raise FeedError("Không nhận được danh sách odds.")
    _cache[div] = (time.monotonic(), rows)
    return rows


async def supplement(matches):
    if not CONFIG.odds_key:
        return []
    now = datetime.now(timezone.utc)
    by_div = {}
    for m in matches:
        if (
            div_of(m) in SPORTS
            and not m.get("scheduleConflict")
            and not any(q["marketType"] == "1X2" and q["bookmaker"].casefold() == "1xbet" for q in inspect_odds(m, now)[0])
        ):
            by_div.setdefault(div_of(m), []).append(m)
    if not by_div:
        return []
    issues = []
    count = 0
    try:
        async with httpx.AsyncClient(timeout=9) as client:
            for div, targets in by_div.items():
                try:
                    rows = await read_sport(client, div, now)
                    for m in targets:
                        quotes = parse_markets(m, rows, datetime.now(timezone.utc))
                        m["quotes"] = quotes + (m.get("quotes") or [])
                        count += bool(quotes)
                except Exception as exc:
                    issues.append(describe(exc))
                    if isinstance(exc, FeedError) or time.monotonic() < _pause:
                        break
    except Exception as exc:
        issues.append(describe(exc))
    if not count and not issues:
        issues.append("Chưa có giá 1X2 khớp đội, giải và giờ đá trong 60 phút gần nhất.")
    if issues:
        msg = " • ".join(dict.fromkeys(issues))
        if count:
            ODDS_HEALTH.note(msg)
        else:
            ODDS_HEALTH.mark_failure(msg)
        return ["The Odds API · " + msg]
    ODDS_HEALTH.mark_success()
    return []

# The Odds API documents "onexbet" as 1xBet (EU). The scores endpoint is
# separately checked before associating a live price with a current score.
_named_live_cache = {}


def named_live_markets(m, events, scores, now):
    div=div_of(m); ko=instant(m.get('kickoffUtc'))
    if div not in SPORTS or not ko or ko>=now or m.get('scheduleConflict'): return []
    hits=[r for r in events if r.get('id') and r.get('sport_key')=='soccer_'+SPORTS[div]
          and instant(r.get('commence_time'))==ko and all(isinstance(r.get(s+'_team'),str) and team(div,r[s+'_team'])==team(div,m[s]['name']) for s in ('home','away'))]
    if len(hits)!=1: return []
    r=hits[0]; matching=[s for s in scores if s.get('id')==r['id'] and s.get('completed') is False]
    if len(matching)!=1: return []
    score=matching[0]; st=instant(score.get('last_update'))
    if not st or not 0<=(now-st).total_seconds()<=90: return []
    if (instant(score.get('commence_time')) != ko or score.get('sport_key') != r['sport_key']
        or any(score.get(s+'_team') != r[s+'_team'] for s in ('home','away'))): return []
    values=score.get('scores') or []
    if len(values)!=2: return []
    mapping={x.get('name'):str(x.get('score')) for x in values}
    if [mapping.get(r[s+'_team']) for s in ('home','away')]!=[str(m['homeScore']),str(m['awayScore'])]: return []
    out=[]
    for book in r.get('bookmakers') or []:
        if book.get('key')!='onexbet' or book.get('title','').casefold()!='1xbet': continue
        for row in book.get('markets') or []:
            if row.get('key')!='h2h': continue
            ts=instant(row.get('last_update'))
            if not ts or not ko<ts<=now or (now-ts).total_seconds()>90: continue
            names={r['home_team']:'HOME','Draw':'DRAW',r['away_team']:'AWAY'}
            raw=row.get('outcomes') or []
            if len(raw)!=3 or {x.get('name') for x in raw}!=set(names): continue
            q=market('1X2',None,book['title'],{names[x['name']]:x.get('price') for x in raw},ts.isoformat(),m['id'])
            if q:
                # Aggregator does not expose a suspension boolean. This is an
                # observed recent quote, not a guarantee that it is tradable.
                out.append(dict(q,mode='LIVE',state=m['state'],score=[m['homeScore'],m['awayScore']],quoteSource='The Odds API · live (quan sát)',timestampKind='updated',suspended=None,eventId=r['id'],scoreCheckedAt=st.isoformat()))
    return out


async def supplement_named_live(m):
    global _pause
    if not CONFIG.odds_key or div_of(m) not in SPORTS: return []
    now=datetime.now(timezone.utc); div=div_of(m); cached=_named_live_cache.get(div)
    if cached and time.monotonic()-cached[0]<90:
        return named_live_markets(m,cached[1],cached[2],now)
    if time.monotonic()<_pause: return []
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            base=f'https://api.the-odds-api.com/v4/sports/soccer_{SPORTS[div]}'
            if not reserve_call(now): return []
            r=await client.get(base+'/odds/',params={'apiKey':CONFIG.odds_key,'bookmakers':'onexbet','markets':'h2h','oddsFormat':'decimal'})
            r.raise_for_status(); events=r.json()
            if not isinstance(events,list): return []
            if not any(x.get('bookmakers') for x in events):
                _named_live_cache[div]=(time.monotonic(),events,[])
                return []
            if not reserve_call(now): return []
            r=await client.get(base+'/scores/',params={'apiKey':CONFIG.odds_key})
            r.raise_for_status(); scores=r.json()
            if not isinstance(scores,list): return []
            _named_live_cache[div]=(time.monotonic(),events,scores)
            return named_live_markets(m,events,scores,datetime.now(timezone.utc))
    except Exception as exc:
        if isinstance(exc,httpx.HTTPStatusError) and exc.response.status_code in (401,403,429): _pause=time.monotonic()+1800
        ODDS_HEALTH.note('Live 1xBet · '+describe(exc));return []
