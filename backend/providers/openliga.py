"""Keyless community Bundesliga schedule/history fallback (ODbL 1.0).
Only scheduled fixtures and explicitly finished regular-time results; no inferred live state.
"""
from datetime import timedelta
import time
import httpx
from backend.core.history import add_history
from backend.core.markets import instant
from backend.providers.feeds import event, utcnow
from backend.providers.base import ProviderHealth
from backend.providers.issues import describe

OPENLIGA_HEALTH=ProviderHealth('openliga','OpenLigaDB · ODbL 1.0',['fixtures','history','FT'])
_cache={}
_retry=0


def parse_row(raw, year):
    if raw.get('leagueShortcut')!='bl1' or str(raw.get('leagueSeason'))!=str(year): return None
    # Source documents UTC in this field; offset-less ISO is explicitly UTC by definition.
    text=raw.get('matchDateTimeUTC')
    if not isinstance(text,str): return None
    dt=instant(text) or instant(text+'Z')
    h,a=raw['team1'],raw['team2']
    if not dt or not raw.get('matchID') or not h.get('teamId') or not a.get('teamId') or h['teamId']==a['teamId'] or not h.get('teamName') or not a.get('teamName'): return None
    row=dict(id='ol_'+str(raw['matchID']),time=dt,division='OL_BL1',league='Đức · Bundesliga',home=h['teamId'],away=a['teamId'],homeName=h['teamName'],awayName=a['teamName'],url='https://www.openligadb.de/')
    if raw.get('matchIsFinished') is True:
        final=[x for x in raw.get('matchResults') or [] if x.get('resultTypeID')==2]
        if len(final)!=1: return None
        scores=[final[0].get('pointsTeam1'),final[0].get('pointsTeam2')]
        if not all(type(x) is int and 0<=x<=40 for x in scores): return None
        row.update(hg=scores[0],ag=scores[1])
    elif raw.get('matchIsFinished') is not False: return None
    return row


async def fetch_openliga(pending=()):
    global _retry
    now=utcnow(); year=now.year-(now.month<7)
    if time.monotonic()<_retry: return [],[],[]
    try:
        all_rows=[]; stamp=now
        async with httpx.AsyncClient(timeout=8) as client:
            for season in (year,year-1):
                old=_cache.get(season)
                if old and time.monotonic()-old[0]<1800:
                    rows,observed=old[1:]
                else:
                    res=await client.get(f'https://api.openligadb.de/getmatchdata/bl1/{season}')
                    res.raise_for_status(); data=res.json()
                    if not isinstance(data,list): raise ValueError('response')
                    rows=[]; seen=set()
                    for raw in data:
                        try:
                            r=parse_row(raw,season)
                            if r and r['id'] not in seen: rows.append(r);seen.add(r['id'])
                        except (KeyError,TypeError,ValueError,AttributeError): continue
                    if not rows: raise ValueError('empty')
                    observed=utcnow(); _cache[season]=(time.monotonic(),rows,observed)
                stamp=min(stamp,observed);all_rows+=rows
        history=[r for r in all_rows if 'hg' in r and r['time']<now]
        finished=[event(r,'OpenLigaDB',stamp,'FT') for r in history if r['id'] in pending]
        upcoming=[]
        for r in all_rows:
            if 'hg' in r or not now<r['time']<now+timedelta(days=7): continue
            m=event(r,'OpenLigaDB',stamp);add_history(m,history,now);upcoming.append(m)
        OPENLIGA_HEALTH.mark_success();return upcoming,finished,[]
    except Exception as exc:
        _retry=time.monotonic()+1800
        OPENLIGA_HEALTH.mark_failure(describe(exc));return [],[],['OpenLigaDB · '+describe(exc)]
