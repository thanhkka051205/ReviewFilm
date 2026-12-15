"""Only completed results from the same competition, before the decision time."""

from datetime import timedelta
from statistics import mean

from backend.core.markets import instant

MIN_SAMPLE = 6


def add_history(m, results, now):
    cutoff = min(instant(m["kickoffUtc"]), now)
    teams = [m[s].get("teamId", m[s]["name"]) for s in ("home", "away")]
    hist = {t: [] for t in teams}
    duels, league = [], []
    seen = set()
    for r in sorted(results, key=lambda x: x["time"], reverse=True):
        if r["time"] + timedelta(hours=2) >= cutoff or r["time"] < cutoff - timedelta(days=365):
            continue
        if r["division"] != m["division"] or r["id"] == m["id"] or r["id"] in seen:
            continue
        seen.add(r["id"])
        h, a = r["home"], r["away"]
        hg, ag = r["hg"], r["ag"]
        league.append((hg, ag))
        if {h, a} == set(teams):
            duels.append(f"{r['homeName']} {hg}–{ag} {r['awayName']}")
        for t, g, c, x, y in ((h, hg, ag, "hx", "ax"), (a, ag, hg, "ax", "hx")):
            if t in hist and len(hist[t]) < 12:
                hist[t].append((g, c, r.get(x), r.get(y), r["time"].isoformat()))
    if duels:
        m["h2h"] = {"status": "DERIVED", "summary": " · ".join(duels[:5]), "count": len(duels)}
    if league:
        m["leagueGoals"] = [mean(v) for v in zip(*league)]
        m["leagueSample"] = len(league)
    for side, team in zip(("home", "away"), teams):
        rows = hist[team]
        entry = m[side]
        entry["sample"] = len(rows)
        if not rows:
            continue
        weights = [0.90 ** i for i in range(len(rows))]
        entry.update(
            recentGoalsFor=sum(w*r[0] for w,r in zip(weights,rows))/sum(weights),
            recentGoalsAgainst=sum(w*r[1] for w,r in zip(weights,rows))/sum(weights),
            goalsFor=mean(r[0] for r in rows),
            goalsAgainst=mean(r[1] for r in rows),
            form=["W" if g > c else "L" if g < c else "D" for g, c, *_ in rows[:5]][::-1],
            lastResult=rows[0][-1],
        )
        xrows = [r for r in rows if None not in r[2:4]]
        if len(xrows) >= MIN_SAMPLE:
            entry.update(
                xgFor=mean(r[2] for r in xrows),
                xgAgainst=mean(r[3] for r in xrows),
                xgStatus="DERIVED",
                xgSample=len(xrows),
            )


def rates(m):
    """Regularize the attack and defense ratios toward league means."""
    h, a = m["home"], m["away"]
    lh, la = m["leagueGoals"]
    center = max(0.4, (lh + la) / 2)

    def ratio(team, side):
        g = team["goals" + side]
        x = team.get("xg" + side)
        if x is not None and team.get("xgSample", 0) >= MIN_SAMPLE:
            g = (g + x) / 2
        n = team["sample"]
        return (g * n + center * 5) / ((n + 5) * center)

    return tuple(
        min(5.0, max(0.12, base * ratio(t, "For") * ratio(o, "Against")))
        for base, t, o in ((lh, h, a), (la, a, h))
    )
