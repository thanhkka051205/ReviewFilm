"""Offline regression for V7. All match/quote payloads in this file are synthetic fixtures."""
import unittest
from copy import deepcopy
from datetime import timedelta
from unittest.mock import patch
from test_v6 import fixture
from backend.core.markets import market
from backend.models.analysis_v7 import analyze_dashboard, live_quotes
from backend.models.ensemble import analyze_match_v6
from backend.providers.feeds import utcnow
from backend.providers.live_api import parse_live, parse_live_odds, parse_stats
from backend.providers.live_public import stage_and_score
from backend.providers.odds_api import named_live_markets
from backend.providers.openliga import parse_row
from backend.providers.sync import unique


class V7Tests(unittest.TestCase):
    def setUp(self):
        self.now=utcnow();self.m=fixture()
        self.m.update(id='af_99',division=39,source='API-Football',state='HALF_TIME',isLive=True,minute=45,homeScore=1,awayScore=0,halfTimeScore=[1,0],kickoffUtc=(self.now-timedelta(minutes=50)).isoformat(),fetchedAt=self.now.isoformat(),quotes=[],liveQuotes=[])
        self.m['home'].update(teamId=101,name='North')
        self.m['away'].update(teamId=202,name='South')
        self.raw={'fixture':{'id':99,'date':self.m['kickoffUtc'],'status':{'short':'HT','elapsed':45}},'league':{'id':39,'season':2026,'country':'England','name':'Premier League'},'teams':{'home':{'id':101,'name':'North'},'away':{'id':202,'name':'South'}},'goals':{'home':1,'away':0},'score':{'halftime':{'home':1,'away':0}}}
    def analyze(self,m=None):
        m=m or self.m
        return analyze_dashboard(m,analyze_match_v6(m,now=self.now),self.now)
    def quote(self,book='1xBet',**changes):
        q=market('1X2',None,book,{'HOME':1.6,'DRAW':4,'AWAY':6},self.now.isoformat(),self.m['id'])
        return dict(q,mode='LIVE',state='HALF_TIME',score=[1,0],suspended=False,quoteSource='fixture test',**changes)
    def test_ht_has_separate_ft_and_h2_probabilities(self):
        a=self.analyze();self.assertEqual(a['status'],'READY');self.assertEqual(a['phase'],'HALF_TIME')
        for period in ('FT','H2'):
            rows=[r for r in a['markets'] if r['marketType']=='1X2' and r['period']==period]
            self.assertEqual(len(rows),3);self.assertAlmostEqual(sum(r['probability'] for r in rows),100,places=1)
        self.assertFalse(any(r['marketType']=='OU_GOALS' and r['threshold']==.5 and r['period']=='FT' for r in a['markets']))
        self.assertTrue(any(r['marketType']=='OU_GOALS' and r['threshold']==.5 and r['period']=='H2' for r in a['markets']))
        self.assertTrue(all(r['range'][0]<=r['probability']<=r['range'][1] for r in a['markets']))
    def test_missing_stale_conflicted_blocks_model(self):
        for change in ({'syncFailed':True},{'scheduleConflict':True},{'homeScore':None},{'minute':20},{'halfTimeScore':[0,0]},{'fetchedAt':(self.now-timedelta(seconds=151)).isoformat()},{'isLive':False}):
            self.assertNotEqual(self.analyze(dict(self.m,**change))['status'],'READY',change)
        m=deepcopy(self.m);m['home']['sample']=0
        self.assertEqual(self.analyze(m)['markets'],[])
    def test_target_books_and_quote_expiry(self):
        q=self.quote();self.m['liveQuotes']=[q]
        a=self.analyze();self.assertEqual(a['targetBooks'],{'1xBet':1,'8xBet':0})
        self.assertTrue(any(r['prices'] for r in a['markets'] if r['period']=='FT'))
        self.assertFalse(any(r['prices'] for r in a['markets'] if r['period']=='H2'))
        for change in ({'fixtureId':'other'},{'mode':'PRE'},{'state':'SECOND_HALF'},{'score':[0,0]},{'suspended':True},{'updatedAt':(self.now-timedelta(seconds=91)).isoformat()}):
            self.assertEqual(live_quotes(dict(self.m,liveQuotes=[dict(q,**change)]),self.now),[],change)
        self.assertEqual(live_quotes(dict(self.m,liveQuotes=[q,dict(q,prices={'HOME':1.7,'DRAW':4,'AWAY':6})]),self.now),[])
    def test_legacy_prematch_price_never_used_live(self):
        self.m['quotes']=[market('1X2',None,'1xBet',{'HOME':1.6,'DRAW':4,'AWAY':6},self.now.isoformat(),self.m['id'])]
        self.assertEqual(self.analyze()['targetBooks']['1xBet'],0)
    def test_api_fixture_parse_and_score_conflict(self):
        m=parse_live(self.raw,self.now);self.assertEqual(m['state'],'HALF_TIME');self.assertEqual(m['homeScore'],1)
        raw=deepcopy(self.raw);raw['score']['halftime']['home']=2
        self.assertIsNone(parse_live(raw,self.now))
        raw=deepcopy(self.raw);raw['fixture']['status']={'short':'2H','elapsed':45}
        m=parse_live(raw,self.now);self.assertEqual((m['state'],m['minute']),('SECOND_HALF',45))
    def test_api_live_unidentified_book_and_suspended(self):
        raw={'fixture':{'id':99,'status':{'elapsed':45}},'status':{'stopped':False,'blocked':False,'finished':False},'update':self.now.isoformat(),'teams':{'home':{'id':101,'goals':1},'away':{'id':202,'goals':0}},'odds':[{'name':'Fulltime Result','values':[{'value':k,'odd':v,'suspended':False,'main':True} for k,v in [('Home',1.6),('Draw',4),('Away',6)]]}]}
        rows=parse_live_odds(raw,self.m,self.now);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['bookmaker'],'Không xác định nhà cái')
        self.m['liveQuotes']=rows;self.assertEqual(self.analyze()['targetBooks']['1xBet'],0)
        raw['status']['blocked']=True;self.assertEqual(parse_live_odds(raw,self.m,self.now),[])
        raw['status']['blocked']=False;raw['odds'][0]['values'][0]['suspended']=True;self.assertEqual(parse_live_odds(raw,self.m,self.now),[])
    def test_named_1xbet_requires_independent_score_and_timestamp(self):
        event={'id':'abc','sport_key':'soccer_epl','commence_time':self.m['kickoffUtc'],'home_team':'North','away_team':'South','bookmakers':[{'key':'onexbet','title':'1xBet','markets':[{'key':'h2h','last_update':self.now.isoformat(),'outcomes':[{'name':'North','price':1.6},{'name':'Draw','price':4},{'name':'South','price':6}]}]}]}
        score={k:event[k] for k in ('id','sport_key','commence_time','home_team','away_team')};score.update(completed=False,last_update=self.now.isoformat(),scores=[{'name':'North','score':'1'},{'name':'South','score':'0'}])
        rows=named_live_markets(self.m,[event],[score],self.now);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['bookmaker'],'1xBet');self.assertIsNone(rows[0]['suspended'])
        self.m['liveQuotes']=rows;self.assertEqual(self.analyze()['targetBooks']['1xBet'],1)
        score['scores'][0]['score']='2';self.assertEqual(named_live_markets(self.m,[event],[score],self.now),[])
        score['scores'][0]['score']='1';event['bookmakers'][0]['title']='8xBet';self.assertEqual(named_live_markets(self.m,[event],[score],self.now),[])
    def test_prematch_and_named_book_filter(self):
        m=fixture();m['quotes'][0]['bookmaker']='8xBet';now=utcnow();a=analyze_dashboard(m,analyze_match_v6(m,now=now),now)
        self.assertEqual(a['phase'],'PRE');self.assertEqual(a['targetBooks']['8xBet'],1);self.assertEqual(a['status'],'READY')
        self.assertFalse(any(r['period']=='H2' for r in a['markets']))
    def test_openliga_only_explicit_final(self):
        row={'leagueShortcut':'bl1','leagueSeason':2026,'matchDateTimeUTC':'2026-12-01T18:00:00Z','matchID':17,'team1':{'teamId':1,'teamName':'A'},'team2':{'teamId':2,'teamName':'B'},'matchIsFinished':True,'matchResults':[{'resultTypeID':1,'pointsTeam1':1,'pointsTeam2':0},{'resultTypeID':2,'pointsTeam1':2,'pointsTeam2':1}]}
        r=parse_row(row,2026);self.assertEqual((r['hg'],r['ag']),(2,1));row['matchResults'].pop();self.assertIsNone(parse_row(row,2026))
        row['matchIsFinished']=False;self.assertNotIn('hg',parse_row(row,2026))
    def test_espn_explicit_ht_only(self):
        e={'liveStatus':{'type':{'state':'in','completed':False,'name':'STATUS_HALFTIME'},'period':1},'liveScores':{'home':'1','away':'0'}}
        self.assertEqual(stage_and_score(e),('HT',[1,0]));e['liveStatus']['type']['state']='pre';self.assertIsNone(stage_and_score(e))
    def test_same_teams_different_competition_not_deduped(self):
        a=fixture();b=deepcopy(a);b['id']='b';b['division']='D1';self.assertEqual(len(list(unique([a,b]))),2)
        b['division']=a['division'];self.assertEqual(len(list(unique([a,b]))),1)
    def test_stats_null_not_zero(self):
        rows=[{'team':{'id':101},'statistics':[{'type':'Total Shots','value':0}]},{'team':{'id':202},'statistics':[{'type':'Total Shots','value':None}]}]
        stats=parse_stats(rows,self.m,self.now.isoformat());self.assertEqual(stats['homeShots'],0);self.assertIsNone(stats['awayShots'])

if __name__=='__main__': unittest.main()
