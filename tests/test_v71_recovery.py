"""Regression for the 566-match V7 diagnostic dump. All fixtures are synthetic."""
import asyncio
import unittest
from copy import deepcopy
from datetime import timedelta
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo
from backend.config import CONFIG
from backend.core.markets import instant
from backend.core.recovery import reconcile_fixtures, recover_history
from backend.core.state_machine import MatchState, parse_match_stage
from backend.models.analysis_v7 import analyze_dashboard
from backend.models.ensemble import analyze_match_v6
from backend.providers.flashscore_provider import _build_truthful_match
from backend.providers.feeds import utcnow
from backend.providers.openfootball_github import parse_openfootball
from backend.providers.scoreboard import attach
from backend.providers.live_public import fetch_public_live
from test_v6 import fixture

class RecoveryTests(unittest.TestCase):
    def test_web_clock_not_live_and_normalized(self):
        self.assertEqual(parse_match_stage('03:00',True).state,MatchState.SCHEDULED)
        self.assertEqual(parse_match_stage('',True).state,MatchState.UNKNOWN)
        with patch.object(CONFIG,'timezone','Asia/Ho_Chi_Minh'):
            m=_build_truthful_match(dict(id='web1',home='A',away='Z',league='ANH: Ngoại hạng Anh',stage='03:00'),True,'2026-12-16','Ngày mai',1)
        self.assertEqual(m['kickoffUtc'],'2026-12-15T20:00:00+00:00')
        self.assertFalse(m['isLive'])
    def test_missing_github_clock_is_unconfirmed(self):
        r,_=parse_openfootball({'matches':[{'date':'2026-12-19','team1':'North','team2':'South'}]},'E0','Sample','https://example.invalid')
        self.assertTrue(r[0]['kickoffUnconfirmed'])
        m=fixture();m['kickoffUnconfirmed']=True
        a=analyze_match_v6(m);v=analyze_dashboard(m,a)
        self.assertEqual(v['status'],'WAITING');self.assertIsNone(a['modelPick']);self.assertFalse(a['canPredict'])
    def test_exact_source_competition_join_keeps_history_and_no_quote_transfer(self):
        m=fixture();other=deepcopy(m);other.update(id='org_1',source='football-data.org',division=2021,quotes=[])
        # The original quote is invalid, so it must not be copied to the official row.
        m['quotes'][0]['fixtureId']='wrong-id'
        other['home']={'name':m['home']['name']};other['away']={'name':m['away']['name']};other.pop('leagueSample');other.pop('leagueGoals')
        result=reconcile_fixtures([m,other],utcnow())
        self.assertEqual(len(result),1);self.assertEqual(result[0]['id'],'org_1')
        self.assertEqual(result[0]['home']['sample'],6);self.assertEqual(result[0]['quotes'],[])
        self.assertEqual(set(result[0]['sourceIds']),{m['id'],other['id']})
    def test_conflicting_kickoffs_quarantined(self):
        a=fixture();b=deepcopy(a);b.update(id='org_1',source='football-data.org',division=2021,kickoffUtc=(instant(a['kickoffUtc'])+timedelta(hours=2)).isoformat())
        rows=reconcile_fixtures([a,b],utcnow());self.assertEqual(len(rows),2);self.assertTrue(all(x['scheduleConflict'] for x in rows))
    def test_date_only_matches_confirmed_source(self):
        a=fixture();b=deepcopy(a);b.update(id='gh_1',source='GitHub • openfootball',kickoffUnconfirmed=True)
        b['kickoffUtc']=(instant(a['kickoffUtc'])-timedelta(hours=1)).isoformat()
        rows=reconcile_fixtures([a,b],utcnow());self.assertEqual(len(rows),1);self.assertFalse(rows[0].get('kickoffUnconfirmed',False))
    def test_history_from_exact_names_same_division(self):
        now=utcnow();m=fixture();m['home']={'name':'North 1'};m['away']={'name':'South 1'};m.pop('leagueSample');m.pop('leagueGoals')
        rows=[]
        for i in range(6):
            for side in ('North 1','South 1'):
                rows.append(dict(id=f'{side}-{i}',division='E0',time=now-timedelta(days=3+i*2),homeName=side,awayName='Other '+str(i),home=side,away='Other '+str(i),hg=2,ag=1))
        recover_history(m,[('test',rows)],now)
        self.assertEqual(m['home']['sample'],6);self.assertEqual(m['away']['sample'],6);self.assertEqual(m['historySource'],'test')
        # A different competition must never be used for filling the missing history.
        empty=fixture();empty['home']={'name':'North 1'};empty['away']={'name':'South 1'};empty.pop('leagueSample');empty.pop('leagueGoals')
        recover_history(empty,[('wrong',[dict(r,division='D1') for r in rows])],now)
        self.assertNotIn('sample',empty['home'])
    def test_espn_ht_available_without_csv(self):
        now=utcnow();e=dict(eventId='77',division='E0',time=now-timedelta(minutes=50),updatedAt=now.isoformat(),display={'home':'North','away':'South'},liveStatus={'type':{'state':'in','completed':False,'name':'STATUS_HALFTIME'},'period':1},liveScores={'home':'1','away':'0'})
        with patch('backend.providers.live_public.load_board',AsyncMock(return_value=[e])),patch('backend.providers.live_public.get_file',AsyncMock(side_effect=OSError('offline'))):
            rows,_=asyncio.run(fetch_public_live())
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['state'],'HALF_TIME');self.assertEqual(rows[0]['halfTimeScore'],[1,0]);self.assertEqual(rows[0]['home']['sample'],0)
    def test_espn_corrects_display_date_when_kickoff_moves(self):
        now=utcnow();m=fixture();m.update(source='GitHub • openfootball',kickoffUnconfirmed=True)
        k=instant(m['kickoffUtc'])+timedelta(hours=2)
        from backend.providers.scoreboard import key
        ev=dict(division=m['division'],time=k,names={s:{key(m['division'],m[s]['name'])} for s in ('home','away')},scheduled=True,eventId='1',odds=[],updatedAt=now.isoformat())
        attach(m,[ev]);self.assertEqual(m['kickoffUtc'],k.isoformat());self.assertFalse(m.get('kickoffUnconfirmed',False));self.assertEqual(m['displayStage'],k.astimezone(ZoneInfo(CONFIG.timezone)).strftime('%H:%M'))

if __name__=='__main__':unittest.main()
