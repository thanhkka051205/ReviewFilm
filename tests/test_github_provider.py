import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import tempfile
from fastapi.testclient import TestClient
from backend.config import CONFIG

from backend.app import app
from backend.database.db import db_session, init_db
from backend.database.picks import save_single
from backend.models.ensemble import analyze_match_v6, build_model_parlays
from backend.providers.openfootball_github import (
    _CACHE,
    fetch_github_football,
    parse_openfootball,
)


def _sample_openfootball_payload(now: datetime):
    matches = []
    # 12 completed league matches with real scores (Arsenal strong home, Wolves weak)
    pairs = [
        ("Arsenal FC", "Wolverhampton Wanderers FC", [3, 0]),
        ("Liverpool FC", "Arsenal FC", [1, 2]),
        ("Arsenal FC", "Chelsea FC", [2, 0]),
        ("Everton FC", "Arsenal FC", [0, 2]),
        ("Arsenal FC", "Brentford FC", [3, 1]),
        ("Fulham FC", "Arsenal FC", [1, 3]),
        ("Wolverhampton Wanderers FC", "Liverpool FC", [0, 3]),
        ("Chelsea FC", "Wolverhampton Wanderers FC", [2, 0]),
        ("Wolverhampton Wanderers FC", "Everton FC", [0, 1]),
        ("Brentford FC", "Wolverhampton Wanderers FC", [2, 1]),
        ("Wolverhampton Wanderers FC", "Fulham FC", [1, 2]),
        ("Chelsea FC", "Everton FC", [1, 1]),
        ("Liverpool FC", "Brentford FC", [2, 0]),
    ]
    for idx, (h, a, ft) in enumerate(pairs):
        d = (now - timedelta(days=30 - idx * 2)).strftime("%Y-%m-%d")
        matches.append(
            {
                "round": f"Matchday {idx + 1}",
                "date": d,
                "time": "15:00",
                "team1": h,
                "team2": a,
                "score": {"ft": ft},
            }
        )
    # 1 upcoming match in 2 days
    up_date = (now + timedelta(days=2)).strftime("%Y-%m-%d")
    matches.append(
        {
            "round": "Matchday 15",
            "date": up_date,
            "time": "20:00",
            "team1": "Arsenal FC",
            "team2": "Wolverhampton Wanderers FC",
        }
    )
    # 1 malformed match (same team) to verify rejection
    matches.append(
        {
            "round": "Bad",
            "date": up_date,
            "team1": "Arsenal FC",
            "team2": "Arsenal FC",
        }
    )
    return {"name": "Premier League 2026/27", "matches": matches}


class TestGitHubOpenFootball(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = CONFIG.db_path
        CONFIG.db_path = Path(self._tmp.name) / "test_gh.db"
        init_db()
        _CACHE.clear()

    def tearDown(self):
        CONFIG.db_path = self._old_db
        self._tmp.cleanup()

    def test_parse_openfootball_and_reject_invalid(self):
        now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
        payload = _sample_openfootball_payload(now)
        rows, rejected = parse_openfootball(payload, "E0", "Anh · Premier League", "https://example.com")
        self.assertEqual(rejected, 1)
        self.assertEqual(len(rows), 14)
        self.assertTrue(all(r["id"].startswith("gh_E0_") for r in rows))
        self.assertEqual(sum(1 for r in rows if "hg" in r), 13)
        self.assertEqual(sum(1 for r in rows if "hg" not in r), 1)

    def test_fetch_github_football_and_model_fallback_without_market_odds(self):
        import asyncio

        now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
        payload = _sample_openfootball_payload(now)

        def fake_download(url: str):
            if "/en.1.json" in url:
                return payload
            return {"name": "Empty", "matches": []}

        with (
            patch("backend.providers.openfootball_github.utcnow", return_value=now),
            patch("backend.providers.openfootball_github._download_json", side_effect=fake_download),
        ):
            matches, settled, warnings = asyncio.run(fetch_github_football())

        self.assertEqual(len(matches), 1)
        m = matches[0]
        self.assertEqual(m["source"], "GitHub • openfootball")
        self.assertEqual(m["home"]["sample"], 6)
        self.assertEqual(m["away"]["sample"], 6)
        self.assertEqual(m["leagueSample"], 13)

        ai = analyze_match_v6(m, now=now)
        # Strict V6.1 invariant: no bookmaker quotes -> canPredict stays False
        self.assertFalse(ai["canPredict"])
        self.assertIsNone(ai["primaryPick"])
        # Honest model reference pick is populated from real GitHub history
        self.assertTrue(ai["dataQuality"]["hasHistory"])
        self.assertIsNotNone(ai["modelPick"])
        self.assertTrue(ai["modelPick"]["isModelReference"])
        self.assertIsNone(ai["modelPick"]["marketOdds"])
        self.assertGreaterEqual(ai["modelPick"]["fairOdds"], 1.50)

        # Manual save of modelPick works, auto-lock does NOT
        m_enriched = dict(m, ai=ai)
        with db_session() as conn:
            self.assertIsNone(save_single(conn, m_enriched, auto=True))
            pid = save_single(conn, m_enriched, auto=False)
            self.assertIsNotNone(pid)

        # Model parlay builds cleanly across 2 distinct matches
        m2 = dict(m, id="gh_D1_second")
        m2["home"] = dict(m["home"], name="Bayern Munich")
        m2["away"] = dict(m["away"], name="Werder Bremen")
        m2["ai"] = analyze_match_v6(m2, now=now)
        parlays = build_model_parlays([m_enriched, m2], now=now)
        self.assertTrue(len(parlays) >= 1)
        self.assertTrue(parlays[0]["isModelReference"])
        self.assertIsNone(parlays[0]["totalMarketOdds"])

    def test_providers_status_lists_openfootball_github(self):
        client = TestClient(app)
        res = client.get("/api/providers/status")
        self.assertEqual(res.status_code, 200)
        ids = {p["providerId"] for p in res.json()["providers"]}
        self.assertIn("openfootball_github", ids)



    def test_model_pick_never_leaks_120_into_150_and_cross_provider_reconcile(self):
        from backend.models.ensemble import choose_model_picks
        from backend.settlement.reconciler import reconcile_all_predictions

        now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
        m = {
            "id": "gh_E0_test150",
            "source": "GitHub • openfootball",
            "league": "Anh · Premier League",
            "dateKey": "2026-12-16",
            "state": "SCHEDULED",
            "kickoffUtc": (now + timedelta(days=2)).isoformat(),
            "fetchedAt": now.isoformat(),
            "home": {"name": "Arsenal FC"},
            "away": {"name": "Chelsea FC"},
        }
        dq = {"hasHistory": True, "score": 65}
        # Only 1.25 fair odds (80%) exists -> must go to model_legs (>=1.20), NEVER model_singles (>=1.50)
        probs = {
            ("1X2", None): {"HOME": 0.80, "DRAW": 0.12, "AWAY": 0.08},
            ("OU_GOALS", 2.5): {"OVER": 0.48, "UNDER": 0.52},
            ("BTTS", None): {"YES": 0.45, "NO": 0.55},  # 0.55 -> fair ~1.82 >= 1.50
        }
        singles, legs = choose_model_picks(m, dq, probs)
        self.assertTrue(all(p["fairOdds"] >= 1.50 for p in singles))
        self.assertTrue(all(p["fairOdds"] >= 1.20 for p in legs))

        # Verify strict empty singles when nothing >= 1.50 & >=55%
        probs_only_120 = {("1X2", None): {"HOME": 0.80, "DRAW": 0.12, "AWAY": 0.08}}
        singles2, legs2 = choose_model_picks(m, dq, probs_only_120)
        self.assertEqual(singles2, [])
        self.assertEqual(len(legs2), 1)
        self.assertLess(legs2[0]["fairOdds"], 1.50)

        # Cross-provider auto-reconciliation by normalized team names + date
        with db_session() as conn:
            conn.execute(
                """INSERT INTO predictions
                (id,match_id,match_name,prediction_kind,market_type,period,selection,threshold,
                 model_prob,fair_odds,market_odds,data_quality_score,model_version,source,status,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    "pred_cross_1",
                    "gh_E0_old_id",
                    "Arsenal FC vs Chelsea FC",
                    "SNIPER",
                    "1X2",
                    "FT",
                    "HOME",
                    None,
                    60.0,
                    1.67,
                    None,
                    65,
                    "6.1.0",
                    "GitHub • openfootball",
                    "PENDING",
                    "2026-12-16T10:00:00+00:00",
                ),
            )
        finished_from_flashscore = [
            {
                "id": "fs_different_id",
                "state": "FINISHED",
                "dateKey": "2026-12-16",
                "displayStage": "FT",
                "homeScore": 2,
                "awayScore": 0,
                "home": {"name": "Arsenal"},
                "away": {"name": "Chelsea"},
            }
        ]
        reconciled = reconcile_all_predictions(finished_from_flashscore, allow_pair_fallback=True)
        self.assertEqual(reconciled, 1)
        with db_session() as conn:
            row = conn.execute("SELECT status, actual_result FROM predictions WHERE id='pred_cross_1'").fetchone()
            self.assertEqual(row["status"], "WON")
            self.assertIn("2-0", row["actual_result"])


if __name__ == "__main__":
    unittest.main()
