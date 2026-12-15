import math
import unittest

from backend.backtesting.engine import run_walk_forward_backtest
from backend.core.identity import are_same_match, detect_team_category
from backend.core.state_machine import MatchState, parse_match_stage
from backend.models.dixon_coles import compute_score_matrix, summarize_matrix
from backend.models.ensemble import analyze_match_v5


class TestCoreAndModels(unittest.TestCase):
    def test_state_machine_stoppage_and_special_states(self):
        self.assertEqual(parse_match_stage("45+7'").state, MatchState.FIRST_HALF_STOPPAGE)
        self.assertEqual(parse_match_stage("45+7'").stoppage_minute, 7)
        self.assertEqual(parse_match_stage("90+10'").state, MatchState.SECOND_HALF_STOPPAGE)
        self.assertEqual(parse_match_stage("90+10'").stoppage_minute, 10)
        self.assertEqual(parse_match_stage("HT").state, MatchState.HALF_TIME)
        self.assertEqual(parse_match_stage("ET").state, MatchState.EXTRA_TIME)
        self.assertEqual(parse_match_stage("PEN").state, MatchState.PENALTIES)
        self.assertEqual(parse_match_stage("Finished").state, MatchState.FINISHED)
        self.assertEqual(parse_match_stage("Postponed").state, MatchState.POSTPONED)
        self.assertEqual(parse_match_stage("Cancelled").state, MatchState.CANCELLED)

    def test_identity_category_separation(self):
        self.assertEqual(detect_team_category("Arsenal"), "FIRST_TEAM")
        self.assertEqual(detect_team_category("Arsenal Women"), "WOMEN")
        self.assertEqual(detect_team_category("Arsenal U21"), "U21")
        self.assertEqual(detect_team_category("Arsenal Reserves"), "RESERVES")
        self.assertFalse(
            are_same_match("Arsenal", "Chelsea", "2026-12-14", "Arsenal Women", "Chelsea", "2026-12-14")
        )
        self.assertFalse(
            are_same_match("Arsenal", "Chelsea", "2026-12-14", "Arsenal U21", "Chelsea U21", "2026-12-14")
        )
        self.assertTrue(
            are_same_match(
                "Man Utd", "Liverpool", "2026-12-14", "Manchester United", "Liverpool", "2026-12-14"
            )
        )

    def test_dixon_coles_normalization_and_monotonicity(self):
        mat = compute_score_matrix(1.65, 1.15, apply_dixon_coles=True)
        summary = summarize_matrix(mat)
        total_1x2 = summary["pHome"] + summary["pDraw"] + summary["pAway"]
        self.assertAlmostEqual(total_1x2, 1.0, places=3)
        ov = summary["overProbs"]
        self.assertGreaterEqual(ov[0.5], ov[1.5])
        self.assertGreaterEqual(ov[1.5], ov[2.5])
        self.assertGreaterEqual(ov[2.5], ov[3.5])
        self.assertGreaterEqual(ov[3.5], ov[4.5])
        for v in ov.values():
            self.assertFalse(math.isnan(v) or math.isinf(v))

    def test_live_90min_and_unsynced_corners_never_fake_zero(self):
        match = {
            "id": "m_live_90",
            "source": "Flashscore",
            "league": "INDONESIA: Super League",
            "state": "SECOND_HALF",
            "isLive": True,
            "minute": 90,
            "stoppageMinute": 0,
            "homeScore": 2,
            "awayScore": 0,
            "home": {"name": "PSIM Yogyakarta", "xgFor": 1.6, "xgStatus": "OBSERVED"},
            "away": {"name": "Arema FC", "xgFor": 1.1, "xgStatus": "OBSERVED"},
            "liveStats": {"synced": False, "corners": None, "cards": None},
            "h2h": {"status": "MISSING"},
        }
        ai = analyze_match_v5(match, min_quality_threshold=20)
        self.assertEqual(ai["corners"]["status"], "MISSING")
        self.assertIsNone(ai["corners"]["pick"])
        if ai.get("primaryPick") and ai["primaryPick"].get("marketType") == "OU_GOALS":
            self.assertLess(ai["primaryPick"]["threshold"], 4.5)

    def test_walk_forward_backtest_metrics(self):
        samples = [
            {
                "home": f"TeamA{i % 4}",
                "away": f"TeamB{i % 4}",
                "homeGoals": (i % 3),
                "awayGoals": ((i + 1) % 2),
                "league": "Test League",
            }
            for i in range(25)
        ]
        res = run_walk_forward_backtest(samples)
        self.assertEqual(res["status"], "OK")
        self.assertEqual(res["sampleSize"], 25)
        self.assertGreaterEqual(res["ensemble"]["brierScore"], 0.0)
        self.assertLessEqual(res["ensemble"]["brierScore"], 2.0)
        self.assertGreater(len(res["calibration"]), 0)


if __name__ == "__main__":
    unittest.main()
