import json
import tempfile
import unittest
from pathlib import Path

from backend.database.db import backup_database, db_session, init_db
from backend.database.migration import migrate_from_json_if_exists
from backend.settlement.reconciler import (
    evaluate_structured_prediction,
    reconcile_all_predictions,
)


class TestSettlementAndDb(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_pitchmind.db"
        init_db(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_structured_settlement_goals_and_1x2(self):
        ft_match = {"state": "FINISHED", "isLive": False, "homeScore": 1, "awayScore": 2}
        self.assertEqual(evaluate_structured_prediction("OU_GOALS", "OVER", 2.5, ft_match), "WON")
        self.assertEqual(evaluate_structured_prediction("OU_GOALS", "OVER", 2.25, ft_match), "WON")
        self.assertEqual(evaluate_structured_prediction("OU_GOALS", "UNDER", 2.5, ft_match), "LOST")
        self.assertEqual(evaluate_structured_prediction("1X2", "AWAY", None, ft_match), "WON")
        self.assertEqual(evaluate_structured_prediction("BTTS", "YES", None, ft_match), "WON")

    def test_parlay_strict_one_loss_rule(self):
        with db_session(self.db_path) as conn:
            legs = [
                {
                    "matchId": "m1",
                    "matchName": "A vs B",
                    "marketType": "OU_GOALS",
                    "selection": "OVER",
                    "threshold": 1.5,
                },
                {
                    "matchId": "m2",
                    "matchName": "C vs D",
                    "marketType": "1X2",
                    "selection": "HOME",
                    "threshold": None,
                },
                {
                    "matchId": "m3",
                    "matchName": "E vs F",
                    "marketType": "BTTS",
                    "selection": "YES",
                    "threshold": None,
                },
            ]
            conn.execute(
                "INSERT INTO predictions (id, match_id, match_name, prediction_kind, market_type, selection, model_prob, fair_odds, model_version, legs_json, status, actual_result, created_at) "
                "VALUES ('p1', '', 'Xien 3', 'PARLAY', 'PARLAY_3', '3_LEGS', 25.0, 4.0, '5.0.0', ?, 'PENDING', '0/3', '2026-12-14T00:00:00Z')",
                (json.dumps(legs),),
            )
        matches = [
            {
                "id": "m1",
                "state": "FINISHED",
                "homeScore": 2,
                "awayScore": 1,
                "home": {"name": "A"},
                "away": {"name": "B"},
            },
            {
                "id": "m2",
                "state": "FINISHED",
                "homeScore": 0,
                "awayScore": 1,
                "home": {"name": "C"},
                "away": {"name": "D"},
            },
            {
                "id": "m3",
                "state": "SCHEDULED",
                "homeScore": None,
                "awayScore": None,
                "home": {"name": "E"},
                "away": {"name": "F"},
            },
        ]
        reconcile_all_predictions(matches, db_path=self.db_path)
        with db_session(self.db_path) as conn:
            row = conn.execute("SELECT status, actual_result FROM predictions WHERE id='p1'").fetchone()
            self.assertEqual(row["status"], "LOST")
            self.assertIn("THUA", row["actual_result"])

    def test_json_migration_creates_backup(self):
        legacy = Path(self.tmp.name) / "pitchmind_store.json"
        legacy.write_text(
            json.dumps(
                {
                    "favorites": ["Arsenal", "Real Madrid"],
                    "history": [
                        {
                            "id": "h1",
                            "match_id": "m1",
                            "match": "Arsenal vs Chelsea",
                            "type": "Sniper",
                            "pick": "Tài 2.5",
                            "prob": 58.0,
                            "odds": 1.85,
                            "status": "PENDING",
                            "timestamp": "2026-12-14T00:00:00Z",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        migrated_count = migrate_from_json_if_exists(legacy, db_path=self.db_path)
        self.assertEqual(migrated_count, 3)
        backup = backup_database(self.db_path)
        self.assertTrue(backup.exists())


if __name__ == "__main__":
    unittest.main()
