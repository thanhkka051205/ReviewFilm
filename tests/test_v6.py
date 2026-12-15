import asyncio
import tempfile
import unittest
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from backend.app import RUNTIME_CACHE, app
from backend.backtesting.replay import metrics
from backend.config import CONFIG
from backend.core.history import add_history
from backend.core.markets import inspect_odds, market, passes
from backend.database.db import db_session, set_setting
from backend.models.ensemble import analyze_match_v6, build_parlay_combinations
from backend.providers.api_football import all_pages, parse_quotes
from backend.providers.feeds import event, utcnow
from backend.providers.football_csv import parse_csv, prices
from backend.providers.scoreboard import attach, decimal, parse_event
from backend.settlement.reconciler import (
    evaluate_structured_prediction,
    reconcile_all_predictions,
)


def fixture(n=1, price=1.5):
    now = utcnow()
    row = dict(
        id=f"uk_E0_{n}",
        time=now + timedelta(hours=5),
        division="E0",
        league="Sample",
        home=f"North {n}",
        away=f"South {n}",
        homeName=f"North {n}",
        awayName=f"South {n}",
    )
    m = event(row, "Football-Data.co.uk", now)
    for side, g, c in (("home", 5.0, 0.1), ("away", 0.1, 5.0)):
        m[side].update(
            goalsFor=g,
            goalsAgainst=c,
            sample=6,
            form=["W"] * 5,
            lastResult=(now - timedelta(days=4)).isoformat(),
        )
    m.update(leagueGoals=[1.6, 1.2], leagueSample=80)
    m["quotes"] = [
        market(
            "1X2",
            None,
            "A",
            dict(HOME=price, DRAW=5, AWAY=6) if price >= 1.4 else dict(HOME=price, DRAW=8, AWAY=12),
            now.isoformat(),
            m["id"],
        )
    ]
    return m


def enrich(m):
    m["ai"] = analyze_match_v6(m)
    return m


class TestPolicy(unittest.TestCase):
    def test_exact_inclusive_limits(self):
        self.assertTrue(passes(80, 1.5, 70, 1.5))
        self.assertTrue(passes(80, 1.2, 70, 1.2))
        for args in [
            (79.9999, 1.6, 90, 1.5),
            (80, 1.499, 80, 1.5),
            (85, 1.199, 95, 1.2),
            (90, 1.6, 69, 1.5),
            (float("nan"), 2, 99, 1.2),
            (100, float("inf"), 99, 1.2),
        ]:
            self.assertFalse(passes(*args))

    def test_threshold_separates_single_from_leg(self):
        ai = analyze_match_v6(fixture(price=1.2))
        self.assertEqual(ai["dataQuality"]["score"], 70)
        self.assertIsNone(ai["primaryPick"])
        self.assertEqual(ai["parlayPick"]["marketOdds"], 1.2)
        self.assertIsNone(analyze_match_v6(fixture(), 71)["primaryPick"])
        ai = analyze_match_v6(fixture())
        self.assertEqual(ai["primaryPick"]["marketOdds"], 1.5)
        self.assertLess(ai["primaryPick"]["fairOdds"], 1.5)

    def test_block_if_missing_stale_future_conflict_or_wrong_match(self):
        for change in [
            dict(quotes=[]),
            dict(state="FINISHED"),
            dict(isLive=True),
            dict(syncFailed=True),
            dict(scheduleConflict=True),
            dict(kickoffUtc=utcnow().isoformat()),
        ]:
            m = fixture()
            m.update(change)
            ai = analyze_match_v6(m)
            self.assertFalse(ai["canPredict"])
            self.assertIsNone(ai["parlayPick"])
        for change in [
            {"fixtureId": "other"},
            {"updatedAt": (utcnow() - timedelta(days=2)).isoformat()},
            {"updatedAt": (utcnow() + timedelta(minutes=5)).isoformat()},
            {"period": "HT"},
        ]:
            m = fixture()
            m["quotes"][0].update(change)
            self.assertFalse(analyze_match_v6(m)["canPredict"])
        m = fixture()
        m["quotes"].append(dict(m["quotes"][0], prices=dict(HOME=1.6, DRAW=5, AWAY=6)))
        self.assertFalse(inspect_odds(m, utcnow())[0])

    def test_odds_not_sufficient_and_no_fallback(self):
        m = fixture()
        m["home"]["sample"] = 5
        self.assertIsNone(analyze_match_v6(m)["primaryPick"])
        for t in ("home", "away"):
            m[t].update(sample=12, goalsFor=1.3, goalsAgainst=1.3)
        self.assertIsNone(analyze_match_v6(m)["primaryPick"])

    def test_no_history_leakage(self):
        m = fixture()
        now = utcnow()
        r = dict(
            home=m["home"]["teamId"],
            away=m["away"]["teamId"],
            homeName="N",
            awayName="S",
            hg=1,
            ag=0,
            time=now - timedelta(days=3),
            division="E0",
            id="past",
        )
        add_history(
            m,
            [r, r, dict(r, id="future", time=now + timedelta(days=1)), dict(r, id="other", division="I1")],
            now,
        )
        self.assertEqual(m["home"]["sample"], 1)
        self.assertEqual(m["h2h"]["count"], 1)

    def test_combined_probability_team_and_book_constraints(self):
        a, b = enrich(fixture(1, 1.2)), enrich(fixture(2, 1.2))
        self.assertEqual(len(build_parlay_combinations([a, b])), 1)
        for m in [a, b]:
            m["ai"]["parlayOptions"][0]["prob"] = 85
        self.assertFalse(build_parlay_combinations([a, b]))
        for m in [a, b]:
            m["ai"]["parlayOptions"][0]["prob"] = 90
        self.assertEqual(build_parlay_combinations([a, b])[0]["independentProb"], 81)
        b["ai"]["parlayOptions"][0]["bookmaker"] = "B"
        self.assertFalse(build_parlay_combinations([a, b]))
        self.assertFalse(build_parlay_combinations([a, a]))

    def test_no_live_settlement_or_false_win_for_empty_sample(self):
        self.assertEqual(
            evaluate_structured_prediction(
                "OU_GOALS", "OVER", 1.5, dict(state="SECOND_HALF", isLive=True, homeScore=3, awayScore=1)
            ),
            "PENDING",
        )
        self.assertIsNone(metrics([])["winRate"])


class TestProviders(unittest.TestCase):
    def test_csv_uk_dst_and_complete_quotes(self):
        raw = b"Div,Date,Time,HomeTeam,AwayTeam,B365H,B365D,B365A\nE0,01/08/2026,16:00,One,Two,1.5,4,8\nE0,bad,16:00,A,B,1,2,3"
        rows, bad = parse_csv(raw)
        self.assertEqual((len(rows), bad, rows[0]["time"].hour), (1, 1, 15))
        self.assertEqual(len(prices(rows[0], utcnow().isoformat())), 1)
        rows[0]["raw"]["B365A"] = ""
        self.assertFalse(prices(rows[0], utcnow().isoformat()))

    def test_api_exact_lines_and_identifiers(self):
        m = fixture()
        row = dict(id="af_43", season=2026, division=39, time=utcnow() + timedelta(hours=2))
        raw = dict(
            fixture=dict(id=43, date=row["time"].isoformat()),
            league=dict(id=39, season=2026),
            update=m["fetchedAt"],
            bookmakers=[
                dict(
                    name="A",
                    bets=[
                        dict(
                            name="Goals Over/Under",
                            values=[
                                dict(value=v, odd=o)
                                for v, o in [
                                    ("Over 2.5", "1.5"),
                                    ("Under 2.5", "2.6"),
                                    ("Under 3.5", "1.6"),
                                    ("Over 2.25", "2"),
                                ]
                            ],
                        ),
                        dict(name="Match Winner - First Half", values=[]),
                    ],
                )
            ],
        )
        self.assertEqual([q["threshold"] for q in parse_quotes(raw, row)], [2.5])
        raw["fixture"]["id"] = 44
        self.assertEqual(parse_quotes(raw, row), [])

    def test_paging_and_failure(self):
        async def run():
            def handler(request):
                page = int(request.url.params["page"])
                return httpx.Response(
                    200, json=dict(paging=dict(current=page, total=2), response=[page], errors=[])
                )

            with patch("backend.providers.api_football._cache", {}):
                async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                    self.assertEqual(await all_pages(client, {"league": 1}), [1, 2])
            with patch("backend.providers.api_football._cache", {}):
                async with httpx.AsyncClient(
                    transport=httpx.MockTransport(
                        lambda r: httpx.Response(200, json={"errors": {"key": "invalid"}})
                    )
                ) as client:
                    with self.assertRaises(ValueError):
                        await all_pages(client, {"league": 1})

        asyncio.run(run())

    def test_espn_prices_observation_and_matching(self):
        self.assertEqual(decimal("-200"), 1.5)
        self.assertEqual(decimal("+125"), 2.25)
        m = fixture()
        stage = dict(type=dict(name="STATUS_SCHEDULED"))
        c = dict(
            status=stage,
            date=m["kickoffUtc"],
            competitors=[dict(homeAway=s, team=dict(displayName=m[s]["name"])) for s in ("home", "away")],
            odds=[
                dict(
                    provider=dict(name="DK"),
                    moneyline={
                        k: {"close": {"odds": v}}
                        for k, v in dict(home="-200", away="+500", draw="+400").items()
                    },
                )
            ],
        )
        obj = dict(uid="s:600~l:700~e:44", id="44", competitions=[c], status=stage, date=m["kickoffUtc"])
        ev = parse_event(obj, m["fetchedAt"])
        m["quotes"] = []
        attach(m, [dict(ev, division="E1")])
        self.assertFalse(m["quotes"])
        attach(m, [ev])
        self.assertEqual(m["quotes"][0]["quoteSource"], "ESPN")
        self.assertTrue(analyze_match_v6(m)["primaryPick"])
        self.assertFalse(analyze_match_v6(m, now=utcnow() + timedelta(minutes=21))["primaryPick"])
        attach(m, [dict(ev, time=ev["time"] + timedelta(minutes=5))])
        self.assertTrue(m["scheduleConflict"])


class TestIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.prev = CONFIG.db_path
        CONFIG.db_path = Path(self.tmp.name) / "test.db"
        self.feed = patch("backend.app.main_feed", new_callable=AsyncMock)
        self.fetch = self.feed.start()
        self.fetch.return_value = ([fixture(1), fixture(2, 1.2), fixture(3, 1.2)], [], [])
        self.client = TestClient(app, client=("127.0.0.1", 50000))
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.feed.stop()
        CONFIG.db_path = self.prev
        self.tmp.cleanup()

    def test_v5_setting_cannot_bypass_min_score(self):
        set_setting("min_quality", "40")
        self.assertEqual(self.client.get("/api/settings").json()["minQuality"], 70)
        self.assertEqual(self.client.patch("/api/settings", json={"min_quality": 69}).status_code, 422)
        self.client.get("/api/matches")
        self.client.patch("/api/settings", json={"min_quality": 95})
        self.assertEqual(self.client.post("/api/matches/uk_E0_1/sniper-pick").status_code, 422)
        self.assertFalse(self.client.get("/api/matches").json()["parlays"])

    def test_save_validation_snapshot_and_repeat(self):
        r = self.client.get("/api/matches").json()
        self.assertEqual(len(r["matches"]), 3)
        p = r["parlays"][0]
        fake = deepcopy(p)
        fake["legs"][0]["marketOdds"] = 99
        self.assertEqual(self.client.post("/api/history/save-parlay", json=fake).status_code, 422)
        fake = deepcopy(p)
        fake["independentProb"] = 100
        self.assertEqual(self.client.post("/api/history/save-parlay", json=fake).status_code, 422)
        for _ in range(2):
            self.assertEqual(self.client.post("/api/history/save-parlay", json=p).status_code, 200)
            self.assertEqual(self.client.post("/api/matches/uk_E0_1/sniper-pick").status_code, 200)
        with db_session() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM predictions").fetchone()[0], 2)
            self.assertEqual(conn.execute("SELECT count(*) FROM prediction_snapshots").fetchone()[0], 2)
        RUNTIME_CACHE["matches"][1]["syncFailed"] = True
        self.assertEqual(self.client.post("/api/history/save-parlay", json=p).status_code, 422)
        self.assertIn("MarketOdds", self.client.get("/api/history/export-csv").text)

    def test_real_rate_only_settled_excludes_manual(self):
        self.client.get("/api/matches")
        self.assertIsNone(self.client.get("/api/history").json()["winRate"])
        m = fixture()
        m.update(state="FINISHED", homeScore=2, awayScore=0)
        reconcile_all_predictions([dict(m, id="wrong_id")])
        self.assertIsNone(self.client.get("/api/history").json()["winRate"])
        reconcile_all_predictions([m])
        self.assertEqual(self.client.get("/api/history").json()["winRate"], 100)
        self.client.post("/api/history/v6_lock_uk_E0_1/settle", json={"status": "LOST"})
        self.assertIsNone(self.client.get("/api/history").json()["winRate"])

    def test_all_cancelled_ticket_is_void(self):
        p = self.client.get("/api/matches").json()["parlays"][0]
        self.client.post("/api/history/save-parlay", json=p)
        reconcile_all_predictions([dict(id=leg["matchId"], state="CANCELLED") for leg in p["legs"]])
        self.assertEqual(self.client.get("/api/history").json()["history"][0]["status"], "VOID")

    def test_refresh_error_never_reuses_lockable_price(self):
        self.client.get("/api/matches")
        self.fetch.side_effect = OSError("offline")
        response = self.client.get("/api/matches?refresh=true").json()
        self.assertFalse(any(m["ai"]["primaryPick"] for m in response["matches"]))
        self.assertFalse(response["parlays"])
