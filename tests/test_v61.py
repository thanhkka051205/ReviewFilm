"""V6.1 regression cases for errors reported in the Windows dashboard."""

import asyncio
import os
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from urllib.error import HTTPError

import httpx
from fastapi.testclient import TestClient

from backend.app import app
from backend.config import CONFIG, configured_key
from backend.core.markets import inspect_odds
from backend.database.db import init_db
from backend.providers import api_football as af
from backend.providers import football_data_provider as fd
from backend.providers import odds_api as oa
from backend.providers import scoreboard as sb
from backend.providers.feeds import utcnow
from backend.providers.issues import describe, provider_error


class TestRepair(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old = CONFIG.db_path
        CONFIG.db_path = Path(self.tmp.name) / "checks.db"
        self.addCleanup(setattr, CONFIG, "db_path", self.old)
        init_db()
        self.now = utcnow()
        ko = (self.now + timedelta(hours=3)).isoformat()
        self.m = {
            "id": "uk_E0_test",
            "division": "E0",
            "source": "Football-Data.co.uk",
            "home": {"name": "Hull"},
            "away": {"name": "Tottenham"},
            "kickoffUtc": ko,
            "fetchedAt": self.now.isoformat(),
            "quotes": [],
        }
        self.q = {
            "id": "123",
            "sport_key": "soccer_epl",
            "home_team": "Hull City",
            "away_team": "Tottenham Hotspur",
            "commence_time": ko,
            "bookmakers": [
                {
                    "title": "Demo",
                    "last_update": self.now.isoformat(),
                    "markets": [
                        {
                            "key": "h2h",
                            "outcomes": [
                                {"name": "Draw", "price": 4.1},
                                {"name": "Hull City", "price": 4.4},
                                {"name": "Tottenham Hotspur", "price": 1.80},
                            ],
                        }
                    ],
                }
            ],
        }

    def test_public_mode_ignores_credentials(self):
        with patch.dict(os.environ, {"PITCHMIND_PUBLIC_ONLY": "1", "THE_ODDS_API_KEY": "dummy"}):
            self.assertEqual(configured_key("THE_ODDS_API_KEY"), "")
        with patch.dict(
            os.environ, {"PITCHMIND_PUBLIC_ONLY": "0", "FOOTBALL_DATA_API_KEY": "  X-Auth-Token: example  "}
        ):
            self.assertEqual(configured_key("FOOTBALL_DATA_API_KEY"), "example")

    def test_the_odds_api_strict_fixture_and_outcomes(self):
        self.m["quotes"] = oa.parse_markets(self.m, [self.q], self.now)
        valid, _ = inspect_odds(self.m, self.now)
        self.assertEqual(valid[0]["quoteSource"], "The Odds API")
        self.assertEqual(valid[0]["prices"]["HOME"], 4.4)
        for change in (
            {"home_team": "Hull City U21"},
            {"home_team": "Tottenham Hotspur"},
            {"sport_key": "soccer_spl"},
            {"commence_time": (self.now + timedelta(minutes=1)).isoformat()},
        ):
            self.assertFalse(oa.parse_markets(self.m, [dict(self.q, **change)], self.now))
        self.assertFalse(oa.parse_markets(self.m, [self.q, self.q], self.now))
        self.q["bookmakers"][0]["markets"][0]["outcomes"].pop()
        self.assertFalse(oa.parse_markets(self.m, [self.q], self.now))

    def test_expired_prices_rejected(self):
        self.q["bookmakers"][0]["last_update"] = (self.now - timedelta(seconds=3601)).isoformat()
        self.assertFalse(oa.parse_markets(self.m, [self.q], self.now))

    def test_local_budget_and_cache(self):
        with (
            patch.object(CONFIG, "odds_daily", 1),
            patch.object(oa, "_cache", {}),
            patch.object(oa, "_pause", 0),
        ):
            client = AsyncMock()
            client.get.return_value = httpx.Response(
                200, json=[self.q], request=httpx.Request("GET", "https://example.invalid")
            )
            for _ in range(2):
                asyncio.run(oa.read_sport(client, "E0", self.now))
            self.assertEqual(client.get.await_count, 1)
            self.assertFalse(oa.reserve_call(self.now))
            self.assertTrue(oa.reserve_call(self.now + timedelta(days=1)))

    def test_espn_day_error_recovered_by_league(self):
        calls = []

        def load(day, scope):
            calls.append(scope)
            if scope == "all":
                raise HTTPError("https://example.invalid", 400, "refused", {}, None)
            return [{"eventId": "xy", "division": "E0", "time": self.now, "updatedAt": self.now.isoformat()}]

        with patch.object(sb, "_cache", {}), patch.object(sb, "read_day", side_effect=load):
            row = {"division": "E0", "time": self.now, "id": "x", "home": "A", "away": "B"}
            data = asyncio.run(sb.load_board([self.now], [row]))
        self.assertEqual(calls, ["all", "eng.1"])
        self.assertEqual(data[0]["eventId"], "xy")
        self.assertIn("400", sb.SCOREBOARD_HEALTH.last_error)

    def test_espn_denial_no_hammer(self):
        with (
            patch.object(sb, "_cache", {}),
            patch.object(sb, "read_day", side_effect=HTTPError("u", 403, "limited", {}, None)) as req,
        ):
            self.assertEqual(
                asyncio.run(sb.load_board([self.now], [{"division": "E0", "time": self.now}])), []
            )
            self.assertEqual(req.call_count, 1)
            self.assertIn("403", sb.SCOREBOARD_HEALTH.last_error)

    def test_official_400_date_retry(self):
        def handler(r):
            self.assertEqual(r.headers["X-Auth-Token"], "SAMPLE")
            if "dateFrom" in r.url.params:
                self.assertIn("dateTo", r.url.params)
                return httpx.Response(400, json={"message": "invalid date"})
            self.assertIn("date", r.url.params)
            return httpx.Response(200, json={"matches": [{"id": 42}]})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with (
            patch.object(CONFIG, "football_data_api_key", "SAMPLE"),
            patch.object(fd, "_retry_after", 0),
            patch.object(httpx, "AsyncClient", return_value=client),
        ):
            self.assertEqual(asyncio.run(fd.fetch_official_matches()), [{"id": 42}])
        self.assertEqual(fd.FOOTBALL_DATA_HEALTH.status, "PARTIAL")

    def test_api_football_plan_error_is_clear_and_collapsed(self):
        msg = {"plan": "Free plan does not have access to this season. Try 2023 or 2024."}
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"errors": msg}))
        )
        with (
            patch.object(CONFIG, "api_football_key", "SECRET-TEST"),
            patch.object(CONFIG, "leagues", "39,140"),
            patch.object(af, "_blocked", {}),
            patch.object(af, "_cache", {}),
            patch.object(af, "_pause", 0),
            patch.object(httpx, "AsyncClient", return_value=client),
        ):
            _, _, errors = asyncio.run(af.fetch_api())
            self.assertEqual(len(errors), 1)
            self.assertIn("2024", errors[0])
            self.assertNotIn("SECRET-TEST", errors[0])

    def test_errors_never_include_keys(self):
        req = httpx.Request("GET", "https://example.invalid?apiKey=TEST_SECRET")
        error = httpx.HTTPStatusError("TEST_SECRET", request=req, response=httpx.Response(401, request=req))
        self.assertNotIn("TEST_SECRET", describe(error))
        self.assertNotIn("TEST_SECRET", provider_error({"key": "TEST_SECRET"}))

    def test_direct_aiscore_keeps_existing_matches(self):
        from backend.providers.feeds import event

        m = event(
            dict(
                id="uk_E0_demo",
                time=self.now + timedelta(hours=2),
                division="E0",
                league="League",
                homeName="One",
                awayName="Two",
                home="One",
                away="Two",
            ),
            "Football-Data.co.uk",
            self.now,
        )
        with (
            patch("backend.app.main_feed", AsyncMock(return_value=([m], [], []))),
            patch("backend.app.official", AsyncMock(return_value=[])),
            patch("backend.app.aiscore_today", AsyncMock(return_value=[])) as scan,
        ):
            with TestClient(app, client=("127.0.0.1", 50001)) as client:
                client.get("/api/matches")
                data = client.get("/api/matches?aiscore=true").json()
                self.assertEqual(scan.await_count, 1)
                self.assertEqual(data["matches"][0]["id"], "uk_E0_demo")
                self.assertEqual(data["priceCoverage"]["priced"], 0)
                self.assertTrue(data.get("aiNote"))

    def test_missing_csv_schedule_uses_confirmed_espn_teams_only(self):
        from backend.providers.football_csv import schedule_from_board

        ev = {
            "time": self.now,
            "division": "E0",
            "names": {"home": {sb.key("E0", "Hull")}, "away": {sb.key("E0", "Spurs")}},
        }
        self.assertIsNone(schedule_from_board(ev, []))
        history = [{"division": "E0", "home": "Tottenham", "away": "Hull"}]
        r = schedule_from_board(ev, history)
        self.assertEqual((r["home"], r["away"]), ("Hull", "Tottenham"))
        self.assertTrue(r["id"].startswith("uk_E0_"))
        history.append({"division": "E0", "home": "Tottenham Hotspur", "away": "Hull"})
        self.assertIsNone(schedule_from_board(ev, history))

    def test_aiscore_refusal_never_returns_fake_rows(self):
        from backend.providers.flashscore_provider import read_aiscore

        page = AsyncMock()
        page.goto.return_value.status = 403
        with self.assertRaisesRegex(ValueError, "403"):
            asyncio.run(read_aiscore(page, 50))
        page.evaluate.assert_not_called()
