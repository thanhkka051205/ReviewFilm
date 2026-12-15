"""Best-effort keyless live scoreboard + historical CSV. Never assumes a kickoff means live."""
import asyncio
import re
from datetime import timedelta
from backend.core.history import add_history
from backend.core.markets import instant
from backend.providers.feeds import event, utcnow
from backend.providers.scoreboard import load_board
from backend.providers.football_csv import get_file, season, schedule_from_board, LEAGUES
from backend.providers.base import ProviderHealth
from backend.providers.issues import describe

PUBLIC_LIVE_HEALTH=ProviderHealth('public_live','ESPN + lịch sử CSV · Live dự phòng',['live_score','halftime','history'])


def stage_and_score(ev):
    status=ev.get('liveStatus') or {}; typ=status.get('type') or {}
    if typ.get('state')!='in' or typ.get('completed') is not False: return None
    scores=ev.get('liveScores') or {}; pair=[]
    for s in ('home','away'):
        v=str(scores.get(s,''));
        if not re.fullmatch(r'\d{1,2}',v) or int(v)>40: return None
        pair.append(int(v))
    name=typ.get('name'); period=status.get('period')
    if name=='STATUS_HALFTIME': return 'HT',pair
    if name not in ('STATUS_IN_PROGRESS','STATUS_FIRST_HALF','STATUS_SECOND_HALF') or period not in (1,2): return None
    clock=str(status.get('displayClock') or '')
    m=re.fullmatch(r"(\d{1,2})(?:\+(\d{1,2}))?(?:['’]|:\d{2})?",clock.strip())
    if not m: return None
    minute=int(m[1]); extra=int(m[2] or 0)
    if period==1 and not 0<=minute<=45 or period==2 and not 46<=minute<=90: return None
    if extra and minute!=(45 if period==1 else 90): return None
    return (f"{minute}+{extra}'" if extra else f"{minute}'"),pair


async def fetch_public_live():
    now=utcnow(); year=now.year-(now.month<7); warnings=[]; out=[]
    try:
        board=await load_board([now,now-timedelta(hours=3)],live=True)
        grouped={}
        for e in board:
            ts=instant(e.get('updatedAt'))
            if not ts or not 0<=(utcnow()-ts).total_seconds()<=150 or not 0<=(now-e['time']).total_seconds()<=4*3600: continue
            state=stage_and_score(e)
            if state: grouped.setdefault(e['division'],[]).append((e,state,ts))
        sem=asyncio.Semaphore(3)
        async def one(div, group):
            async with sem:
                try:
                    rows=[]
                    for y in (year, year-1):
                        try:
                            completed,_,_,_=await get_file(f'mmz4281/{season(y)}/{div}.csv',div)
                            rows.extend(completed)
                        except Exception as exc:
                            warnings.append(f'{div} · {describe(exc)}')
                    for e,(stage,score),stamp in group:
                        r=schedule_from_board(e,rows)
                        if not r:
                            # Publish the scoreboard even if CSV cannot identify the teams.
                            # History and prices remain absent until verified independently.
                            h,a=e.get('display',{}).get('home'),e.get('display',{}).get('away')
                            if not h or not a or h==a: continue
                            r=dict(id='espn_'+str(e['eventId']),division=div,league=LEAGUES[div],time=e['time'],home=h,away=a,homeName=h,awayName=a,url='https://www.espn.com/soccer/scoreboard')
                        if any(x['id']==r['id'] for x in rows): continue
                        r.update(hg=score[0],ag=score[1]);m=event(r,'ESPN',stamp,stage)
                        m.update(espnId=e['eventId'],halfTimeScore=score if stage=='HT' else None,liveQuotes=[])
                        if rows: m['historySource']='Football-Data.co.uk'
                        add_history(m,rows,stamp);out.append(m)
                except Exception as exc: warnings.append(f'{div} · {describe(exc)}')
        await asyncio.gather(*(one(d,g) for d,g in grouped.items()))
        if warnings: PUBLIC_LIVE_HEALTH.note(' · '.join(warnings))
        elif out: PUBLIC_LIVE_HEALTH.mark_success()
        else: PUBLIC_LIVE_HEALTH.note('Không có trận live khớp dữ liệu hoặc nguồn không trả về.')
    except Exception as exc:
        PUBLIC_LIVE_HEALTH.mark_failure(describe(exc));warnings.append(describe(exc))
    return out,warnings
