"""Conservative fixture reconciliation and history recovery; never copy quotes across IDs."""
from collections import defaultdict
from copy import deepcopy
from datetime import timedelta
from zoneinfo import ZoneInfo
from backend.config import CONFIG
from backend.core.history import add_history
from backend.core.identity import build_match_fingerprint, normalize_team_name, strip_accents
from backend.core.markets import instant, inspect_odds

# Numeric identifiers are provider-specific, not global IDs.
ORG = {2021:'E0',2016:'E1',2002:'D1',2019:'I1',2014:'SP1',2015:'F1',2003:'N1',2017:'P1'}
AF = {39:'E0',40:'E1',41:'E2',42:'E3',78:'D1',79:'D2',135:'I1',136:'I2',140:'SP1',141:'SP2',61:'F1',62:'F2',88:'N1',94:'P1',144:'B1',179:'SC0',203:'T1',197:'G1'}
LEAGUES = {
    'anh ngoai hang':'E0','anh premier league':'E0','england premier league':'E0',
    'anh championship':'E1','anh hang nhat':'E1','england championship':'E1',
    'duc bundesliga':'D1','germany bundesliga':'D1','duc bundesliga 2':'D2',
    'y serie a':'I1','italy serie a':'I1','y serie b':'I2',
    'tay ban nha la liga':'SP1','spain la liga':'SP1','tay ban nha laliga':'SP1',
    'tay ban nha segunda':'SP2','phap ligue 1':'F1','france ligue 1':'F1',
    'phap ligue 2':'F2','ha lan eredivisie':'N1','bo dao nha liga portugal':'P1',
    'bo dao nha primeira liga':'P1','scotland premiership':'SC0',
}
import re

def division(m):
    source=m.get('source'); raw=m.get('division')
    if source=='football-data.org': return ORG.get(raw)
    if source=='API-Football': return AF.get(raw)
    if raw=='OL_BL1': return 'D1'
    if isinstance(raw,str) and re.fullmatch(r'(?:E[0-3C]|SP[12]|D[12]|I[12]|F[12]|N1|B1|P1|G1|T1|SC[0-3])',raw): return raw
    text=strip_accents(m.get('league','')).lower().replace('đ','d')
    return LEAGUES.get(re.sub(r'[^a-z0-9]+',' ',text).strip())


def pair(m):
    return tuple(normalize_team_name(m[s]['name']) for s in ('home','away'))


def localize(m, now):
    ko=instant(m.get('kickoffUtc'))
    if not ko: return
    tz=ZoneInfo(CONFIG.timezone); local=ko.astimezone(tz)
    off=(local.date()-now.astimezone(tz).date()).days
    from backend.providers.flashscore_provider import _vn_date_label
    m.update(dateKey=local.date().isoformat(),dayOffset=off,dateLabel=_vn_date_label(local,off),isToday=off==0,
             fingerprint=build_match_fingerprint(m['home']['name'],m['away']['name'],local.date().isoformat(),m['league']))
    if m['state'] in ('SCHEDULED','LINEUPS_AVAILABLE'):
        m['displayStage']=local.strftime('%H:%M') if not m.get('kickoffUnconfirmed') else 'Chờ giờ đá'


def reconcile_fixtures(rows, now):
    """Same known competition + ordered teams + same kickoff, or one explicit date-only listing.
    Never collapse two exact but conflicting kickoff times into a trusted fixture.
    """
    groups=defaultdict(list); other=[]; seen=set()
    priority={'API-Football':0,'football-data.org':1,'ESPN':2,'OpenLigaDB':3,'Football-Data.co.uk':4,'Flashscore.vn':5,'GitHub • openfootball':6}
    for raw in rows:
        if raw['id'] in seen: continue
        seen.add(raw['id']); m=deepcopy(raw); div=division(m)
        if not div:
            other.append(m);continue
        if m.get('division') is None: m['division']=div
        groups[div,pair(m)].append(m)
    for group in groups.values():
        # Exact UTC fixtures group together; date-only GitHub listings can be attached
        # only if there is a single precise fixture for the same local date.
        exact=defaultdict(list); loose=[]
        for m in group:
            ko=instant(m.get('kickoffUtc'))
            if ko and not m.get('kickoffUnconfirmed'): exact[ko].append(m)
            else: loose.append(m)
        for m in loose:
            # A live row without verified kickoff must stay separate, never guess.
            if not m.get('kickoffUnconfirmed') or m.get('isLive'):
                other.append(m);continue
            hits=[k for k,ms in exact.items() if m.get('dateKey') in {r.get('dateKey') for r in ms}]
            if len(hits)==1: exact[hits[0]].append(m)
            else: other.append(m)
        for ko, ms in exact.items():
            # Keep the freshest actual scoreboard when states disagree with a stale schedule.
            def rank(m):
                stamp=instant(m.get('fetchedAt'))
                return (bool(m.get('syncFailed')),bool(m.get('kickoffUnconfirmed')),
                        not(m.get('isLive') or m.get('state')=='FINISHED'),
                        -len(inspect_odds(m,now)[0]) if m.get('state') in ('SCHEDULED','LINEUPS_AVAILABLE') else 0,
                        priority.get(m['source'],8),-(stamp.timestamp() if stamp else 0))
            m=min(ms,key=rank)
            # Conflicting live/final scores are never treated as verified.
            scores={(r.get('homeScore'),r.get('awayScore')) for r in ms if (r.get('isLive') or r.get('state')=='FINISHED') and r.get('homeScore') is not None and r.get('awayScore') is not None}
            if len(scores)>1: m['scheduleConflict']=True
            # Same teams and competition on one local day with different exact times:
            # keep separate but visibly quarantine until a provider confirms.
            if any(k!=ko and abs((k-ko).total_seconds())<=12*3600 for k in exact):
                m['scheduleConflict']=True
            m['sourceIds']=sorted({r['id'] for r in ms}|{i for r in ms for i in r.get('sourceIds',[])})
            m['sourceNames']=sorted({r['source'] for r in ms}|{i for r in ms for i in r.get('sourceNames',[])})
            # Only history aggregates, never prices/stats/score or source-native IDs.
            valid=[r for r in ms if r.get('leagueSample',0)>=12 and all(r[s].get('sample',0)>=6 and instant(r[s].get('lastResult')) for s in ('home','away'))]
            if valid:
                def hist_rank(r): return (min(instant(r[s]['lastResult']) for s in ('home','away')),min(r[s]['sample'] for s in ('home','away')))
                best=max(valid,key=hist_rank)
                if best is not m and (m not in valid or hist_rank(best)>hist_rank(m)):
                    for s in ('home','away'):
                        for key in ('sample','form','lastResult','goalsFor','goalsAgainst','recentGoalsFor','recentGoalsAgainst','xgFor','xgAgainst','xgSample','xgStatus'):
                            if key in best[s]: m[s][key]=deepcopy(best[s][key])
                    for key in ('leagueGoals','leagueSample','h2h'):
                        if key in best: m[key]=deepcopy(best[key])
                    m['historySource']=best.get('historySource',best['source'])
            localize(m,now);other.append(m)
    return other


def recover_history(m, datasets, now):
    """Find one complete history dataset for the known league and exact team aliases.
    No cross-league mixing, no duplicate sampling and no cross-source odds transfer.
    """
    div=division(m); ko=instant(m.get('kickoffUtc'))
    if not div or not ko or m.get('kickoffUnconfirmed') or m.get('scheduleConflict'): return
    baseline=min((instant(m[s].get('lastResult')) or now-timedelta(days=999) for s in ('home','away'))) if m.get('leagueSample',0)>=12 and all(m[s].get('sample',0)>=6 for s in ('home','away')) else now-timedelta(days=999)
    best=None
    for label, rows in datasets:
        result=[]; seen={}; conflicts=set()
        for r in rows:
            if r.get('division')!=div or not all(type(r.get(k)) is int and 0<=r[k]<=40 for k in ('hg','ag')): continue
            if not r.get('homeName') or not r.get('awayName'): continue
            a,b=(normalize_team_name(r[s+'Name']) for s in ('home','away'))
            if a==b: continue
            key=(r['time'].date(),a,b); score=(r['hg'],r['ag'])
            if key in seen:
                if seen[key]!=score: conflicts.add(key)
                continue
            seen[key]=score
            result.append((key,dict(r,home=a,away=b)))
        candidate={k:deepcopy(v) for k,v in m.items() if k not in ('leagueGoals','leagueSample','h2h')};candidate['division']=div
        for s,t in zip(('home','away'),pair(m)):
            candidate[s]={'name':m[s]['name'],'teamId':t}
        add_history(candidate,[r for key,r in result if key not in conflicts],now)
        if candidate.get('leagueSample',0)<12 or any(candidate[s].get('sample',0)<6 or not instant(candidate[s].get('lastResult')) for s in ('home','away')): continue
        recent=min(instant(candidate[s]['lastResult']) for s in ('home','away'))
        if recent<=baseline: continue
        if best is None or recent>best[0]: best=(recent,label,candidate)
    if not best: return
    _,label,candidate=best
    for s in ('home','away'):
        m[s].update({k:v for k,v in candidate[s].items() if k not in ('name','teamId')})
    for k in ('leagueGoals','leagueSample','h2h'):
        if k in candidate:m[k]=candidate[k]
    m['historySource']=label
