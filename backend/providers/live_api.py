"""API-Football live fixtures/statistics, with explicit data ages and no bookmaker guessing."""
import re
from datetime import timedelta
import httpx
from backend.config import CONFIG
from backend.core.history import add_history
from backend.core.markets import instant, market
from backend.providers.api_football import request, parse_fixture, SEASON_HISTORY
from backend.providers.base import ProviderHealth
from backend.providers.feeds import event, utcnow
from backend.providers.issues import describe

LIVE_HEALTH = ProviderHealth('api_football_live','API-Football · Live', ['live_score','halftime','statistics','live_odds'],status='READY' if CONFIG.api_football_key else 'UNCONFIGURED')


def stage_for(short, elapsed, extra=None):
    if short == 'HT':
        return 'HT'
    if type(elapsed) is not int:
        return None
    if short == '1H' and 0 <= elapsed <= 45:
        return f"45+{extra}'" if elapsed == 45 and type(extra) is int and extra > 0 else f"{elapsed}'"
    if short == '2H' and 46 <= elapsed <= 90:
        return f"90+{extra}'" if elapsed == 90 and type(extra) is int and extra > 0 else f"{elapsed}'"
    if short == '2H' and elapsed == 45:
        return "45'"  # exact state is replaced below using provider's 2H flag
    return None


def pair(obj):
    if not isinstance(obj, dict):
        return None
    vals = [obj.get('home'),obj.get('away')]
    return vals if all(type(x) is int and 0 <= x <= 40 for x in vals) else None


def parse_live(raw, stamp):
    f,l=raw['fixture'],raw['league']
    row = parse_fixture(raw,l['id'],l['season'])
    status=f['status']; short=status['short']; elapsed=status.get('elapsed')
    stage=stage_for(short,elapsed,status.get('extra'))
    score=pair(raw.get('goals'))
    if not stage or score is None or row['time'] > stamp:
        return None
    ht=pair((raw.get('score') or {}).get('halftime'))
    if ht is not None and (any(x>y for x,y in zip(ht,score)) or short=='HT' and ht!=score):
        return None
    row.update(hg=score[0],ag=score[1]); m=event(row,'API-Football',stamp,stage)
    if short=='2H' and elapsed==45:
        m.update(state='SECOND_HALF',minute=45,displayStage="45' (H2)")
    m.update(season=l['season'],halfTimeScore=ht,liveQuotes=[])
    add_history(m,SEASON_HISTORY.get((l['id'],l['season']),[]),stamp)
    return m


def parse_live_odds(raw,m,now):
    if str((raw.get('fixture') or {}).get('id')) != m['id'][3:]:
        return []
    status=raw.get('status') or {}
    if any(status.get(k) is not False for k in ('stopped','blocked','finished')):
        return []
    stamp=instant(raw.get('update'))
    if not stamp or not 0 <= (now-stamp).total_seconds() <= 90:
        return []
    # API-Sports live response has no trustworthy bookmaker identity. Never call it 1xBet or 8xBet.
    teams=raw.get('teams') or {}
    if [teams.get(s,{}).get('goals') for s in ('home','away')] != [m['homeScore'],m['awayScore']]:
        return []
    if any(teams.get(s,{}).get('id') != m[s]['teamId'] for s in ('home','away')):
        return []
    raw_elapsed=(raw.get('fixture') or {}).get('status',{}).get('elapsed')
    if raw_elapsed != m.get('minute'):
        return []
    out=[]
    for bet in raw.get('odds') or []:
        kind={'Fulltime Result':'1X2','Match Winner':'1X2','Goals Over/Under':'OU_GOALS','Both Teams To Score':'BTTS','Both Teams Score':'BTTS'}.get(bet.get('name'))
        if not kind: continue
        lines={}; conflicts=set()
        for v in bet.get('values') or []:
            if v.get('suspended') is not False or v.get('main') is False: continue
            sel=str(v.get('value','')).upper(); line=None
            if kind=='OU_GOALS':
                if sel not in ('OVER','UNDER') or not re.fullmatch(r'[0-4]\.5',str(v.get('handicap'))): continue
                line=float(v['handicap'])
            elif v.get('handicap') not in (None,''): continue
            dest=lines.setdefault(line,{})
            if sel in dest: conflicts.add(line)
            dest[sel]=v.get('odd')
        for line,nums in lines.items():
            if line in conflicts: continue
            q=market(kind,line,'Không xác định nhà cái',nums,stamp.isoformat(),m['id'])
            if q: out.append(dict(q,mode='LIVE',quoteSource='API-Football · live',timestampKind='updated',state=m['state'],score=[m['homeScore'],m['awayScore']],suspended=False))
    return out


def parse_stats(rows,m,stamp):
    stats={}
    for side in ('home','away'):
        matches=[r for r in rows if (r.get('team') or {}).get('id')==m[side]['teamId']]
        if len(matches)!=1: return {}
        values={x.get('type'):x.get('value') for x in matches[0].get('statistics') or []}
        for name,key in [('Total Shots','Shots'),('Shots on Goal','OnTarget'),('Red Cards','RedCards'),('Yellow Cards','YellowCards'),('Corner Kicks','Corners')]:
            value=values.get(name)
            stats[side+key]=value if type(value) is int and 0<=value<=100 else None
    for name,a,b in [('corners','homeCorners','awayCorners'),('cards','homeYellowCards','awayYellowCards')]:
        stats[name]=stats[a]+stats[b] if None not in (stats[a],stats[b]) else None
    return dict(stats,synced=any(v is not None for v in stats.values()),observedAt=stamp)


async def fetch_live(selected_id=None):
    if not CONFIG.api_football_key: return [],[]
    now=utcnow(); out=[]; warnings=[]
    try:
        leagues={int(t.strip().split(':')[0]) for t in CONFIG.leagues.split(',') if t.strip()}
        async with httpx.AsyncClient(timeout=10) as client:
            data=await request(client,'fixtures',{'live':'all'},CONFIG.live_poll_seconds)
            stamp=instant(data.get('_pitchmindObservedAt'))
            if not stamp or not 0<=(now-stamp).total_seconds()<=150:
                # A fresh network response may have arrived just after the start of this call.
                now=utcnow()
                if not stamp or not 0<=(now-stamp).total_seconds()<=150: raise ValueError('stale')
            for raw in data['response']:
                try:
                    if raw['league']['id'] not in leagues: continue
                    m=parse_live(raw,stamp)
                    if m: out.append(m)
                except (ValueError,TypeError,KeyError,AttributeError): continue
            selected=next((m for m in out if m['id']==selected_id),None)
            if selected:
                for endpoint,ttl in [('fixtures/statistics',120),('odds/live',60)]:
                    try:
                        res=await request(client,endpoint,{'fixture':int(selected['id'][3:])},ttl)
                        if endpoint=='fixtures/statistics':
                            stat_stamp=instant(res.get('_pitchmindObservedAt'))
                            if stat_stamp and 0 <= (utcnow()-stat_stamp).total_seconds() <= 150:
                                selected['liveStats']=parse_stats(res['response'],selected,res.get('_pitchmindObservedAt'))
                        else:
                            selected['liveQuotes']=[q for raw in res['response'] for q in parse_live_odds(raw,selected,utcnow())]
                    except Exception as e: warnings.append(f'{endpoint} · {describe(e)}')
        if warnings: LIVE_HEALTH.note(' · '.join(warnings))
        else: LIVE_HEALTH.mark_success()
    except Exception as e:
        LIVE_HEALTH.mark_failure(describe(e)); warnings.append('Live API · '+describe(e))
    return out,warnings
