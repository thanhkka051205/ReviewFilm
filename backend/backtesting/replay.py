"""Replay V6 on public pre-closing prices. No per-price timestamp exists in the archive."""

import argparse
import asyncio
import json
from collections import defaultdict
from datetime import timedelta
from itertools import groupby
from math import sqrt
from pathlib import Path

from backend.core.history import add_history
from backend.models.ensemble import analyze_match_v6, build_parlay_combinations
from backend.providers.feeds import event
from backend.providers.football_csv import (
    LEAGUES,
    UK,
    get_file,
    parse_csv,
    prices,
    season,
)
from backend.settlement.reconciler import evaluate_structured_prediction

DIVS = tuple(LEAGUES)
YEARS = (2023, 2024, 2025, 2026)


def metrics(items):
    n = len(items)
    won = sum(items)
    if not n:
        return {"n": 0, "won": 0, "winRate": None, "wilson95": None}
    z = 1.95996398454
    p = won / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return {
        "n": n,
        "won": won,
        "winRate": round(100 * p, 2),
        "wilson95": [round(100 * x, 2) for x in (center - half, center + half)],
    }


def replay(rows, min_quality=70):
    history = defaultdict(list)
    actual = {}
    singles, legs, tickets, examples = [], [], [], []
    evaluated = ready = warmup = 0
    leg_details = []

    def day(r):
        return r["time"].astimezone(UK).date()

    def won(mid, pk):
        r = actual[mid]
        return (
            evaluate_structured_prediction(
                pk["marketType"],
                pk["selection"],
                pk["threshold"],
                {"state": "FINISHED", "homeScore": r["hg"], "awayScore": r["ag"]},
            )
            == "WON"
        )

    for date, batch in groupby(sorted(rows, key=lambda r: r["time"]), day):
        today = list(batch)
        if date.isoformat() < "2024-07-01":
            warmup += len(today)
        else:
            # The archived files have no quote timestamps. This hypothetical clock
            # tests eligibility conditional on fresh prices, never for publishing.
            clock = today[0]["time"] - timedelta(minutes=1)
            pool = []
            for r in today:
                evaluated += 1
                m = event(
                    {k: v for k, v in r.items() if k not in ("hg", "ag", "hx", "ax", "raw")},
                    "Historical replay",
                    clock,
                )
                m["quotes"] = prices(r, clock.isoformat())
                add_history(m, history[r["division"]], clock)
                m["ai"] = ai = analyze_match_v6(m, min_quality, now=clock)
                ready += int(ai["dataQuality"]["canPredict"])
                if ai["parlayPick"]:
                    pool.append(m)
            combos = build_parlay_combinations(pool, now=clock)
            actual.update({r["id"]: r for r in today})
            for m in pool:
                ai = m["ai"]
                legs.append(won(m["id"], ai["parlayPick"]))
                best = ai["parlayPick"]
                leg_details.append(
                    dict(
                        date=str(date),
                        division=m["division"],
                        home=m["home"]["name"],
                        away=m["away"]["name"],
                        pick=best["pick"],
                        prob=round(best["prob"], 3),
                        odds=best["marketOdds"],
                        bookmaker=best["bookmaker"],
                        score=best["score"],
                        won=legs[-1],
                    )
                )
                if ai["primaryPick"]:
                    pk = ai["primaryPick"]
                    singles.append(won(m["id"], pk))
                    examples.append(
                        dict(
                            date=str(date),
                            division=m["division"],
                            home=m["home"]["name"],
                            away=m["away"]["name"],
                            pick=pk["pick"],
                            prob=round(pk["prob"], 2),
                            odds=pk["marketOdds"],
                            bookmaker=pk["bookmaker"],
                            score=pk["score"],
                            won=singles[-1],
                        )
                    )
            for ticket in combos:
                tickets.append(all(won(l["matchId"], l) for l in ticket["legs"]))
        for r in today:
            history[r["division"]].append(r)
    return dict(
        warmup=warmup,
        evaluated=evaluated,
        ready=ready,
        minQuality=min_quality,
        singles=metrics(singles),
        bestLegPerMatch=metrics(legs),
        parlays=metrics(tickets),
        singleDetails=examples,
        legDetails=leg_details,
        note="Mô phỏng theo ngày giờ Anh, giả định odds trước khi đóng còn hạn. Không có thời điểm từng giá để xác minh. Chân xiên được thống kê riêng, không phải tỷ lệ thắng vé.",
    )


async def collect(folder=None):
    sem = asyncio.Semaphore(4)

    async def load(div, year):
        async with sem:
            if folder:
                return parse_csv((Path(folder) / f"{div}{season(year)}.csv").read_bytes(), True, div)[0]
            return (await get_file(f"mmz4281/{season(year)}/{div}.csv", div))[0]

    batches = await asyncio.gather(*(load(d, y) for d in DIVS for y in YEARS))
    return [r for batch in batches for r in batch]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Kiểm định V6, 22 giải châu Âu từ mùa 2024/25.")
    parser.add_argument("--folder", help="Thư mục CSV ngoại tuyến, tên tệp dạng E02526.csv")
    parser.add_argument("--quality", type=int, default=70, choices=range(70, 101))
    args = parser.parse_args()
    print(json.dumps(replay(asyncio.run(collect(args.folder)), args.quality), ensure_ascii=False, indent=2))
