"""
PitchMind AI Pro V5.0 — Walk-Forward Chronological Backtesting Engine
Zero future leakage: predicts each match using ONLY prior historical matches,
then updates team stats & Elo after recording the out-of-sample prediction.
"""

from __future__ import annotations

from typing import Any, Dict, List

from backend.backtesting.calibration import (
    build_reliability_bins,
    compute_brier_1x2,
    compute_log_loss_1x2,
    compute_rps_1x2,
)
from backend.models.dixon_coles import compute_score_matrix, summarize_matrix
from backend.models.elo import elo_1x2_probabilities, expected_score


def run_walk_forward_backtest(matches_chronological: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Input: chronologically sorted finished matches:
      [{"home": str, "away": str, "homeGoals": int, "awayGoals": int, "league": str}, ...]
    """
    if len(matches_chronological) < 5:
        return {
            "status": "INSUFFICIENT_DATA",
            "sampleSize": len(matches_chronological),
            "message": "Chưa đủ dữ liệu trận đấu lịch sử đã kết thúc để chạy walk-forward backtest (cần >= 5 trận).",
        }

    # Online-only rolling state (strictly chronological)
    elo_map: Dict[str, float] = {}
    gf_hist: Dict[str, List[int]] = {}
    ga_hist: Dict[str, List[int]] = {}

    ens_probs, elo_probs, base_probs = [], [], []
    outcomes: List[int] = []
    binary_home_probs, binary_home_y = [], []

    for m in matches_chronological:
        h, a = m["home"], m["away"]
        hg, ag = int(m["homeGoals"]), int(m["awayGoals"])
        y = 0 if hg > ag else (1 if hg == ag else 2)

        # 1. Predict BEFORE observing (hg, ag)
        rh = elo_map.get(h, 1500.0)
        ra = elo_map.get(a, 1500.0)
        ep = elo_1x2_probabilities(rh, ra)

        h_att = sum(gf_hist.get(h, [1.4])[-8:]) / len(gf_hist.get(h, [1.4])[-8:])
        a_att = sum(gf_hist.get(a, [1.2])[-8:]) / len(gf_hist.get(a, [1.2])[-8:])
        h_def = sum(ga_hist.get(h, [1.2])[-8:]) / len(ga_hist.get(h, [1.2])[-8:])
        a_def = sum(ga_hist.get(a, [1.3])[-8:]) / len(ga_hist.get(a, [1.3])[-8:])

        lam_h = 0.55 * h_att + 0.45 * a_def
        lam_a = 0.55 * a_att + 0.45 * h_def
        mat = compute_score_matrix(lam_h, lam_a, apply_dixon_coles=True)
        sm = summarize_matrix(mat)

        blend = (
            0.80 * sm["pHome"] + 0.20 * ep[0],
            0.80 * sm["pDraw"] + 0.20 * ep[1],
            0.80 * sm["pAway"] + 0.20 * ep[2],
        )

        ens_probs.append(blend)
        elo_probs.append(ep)
        base_probs.append((0.45, 0.27, 0.28))  # League historical prior baseline
        outcomes.append(y)
        binary_home_probs.append(blend[0])
        binary_home_y.append(1 if y == 0 else 0)

        # 2. Update rolling state AFTER prediction
        gf_hist.setdefault(h, []).append(hg)
        ga_hist.setdefault(h, []).append(ag)
        gf_hist.setdefault(a, []).append(ag)
        ga_hist.setdefault(a, []).append(hg)

        sh = 1.0 if hg > ag else (0.5 if hg == ag else 0.0)
        eh = expected_score(rh, ra)
        elo_map[h] = rh + 24.0 * (sh - eh)
        elo_map[a] = ra + 24.0 * ((1.0 - sh) - (1.0 - eh))

    ens_acc = sum(1 for p, y in zip(ens_probs, outcomes) if p.index(max(p)) == y) / len(outcomes)
    elo_acc = sum(1 for p, y in zip(elo_probs, outcomes) if p.index(max(p)) == y) / len(outcomes)

    return {
        "status": "OK",
        "sampleSize": len(outcomes),
        "ensemble": {
            "brierScore": compute_brier_1x2(ens_probs, outcomes),
            "logLoss": compute_log_loss_1x2(ens_probs, outcomes),
            "rps": compute_rps_1x2(ens_probs, outcomes),
            "accuracy": round(ens_acc * 100.0, 1),
        },
        "eloBaseline": {
            "brierScore": compute_brier_1x2(elo_probs, outcomes),
            "logLoss": compute_log_loss_1x2(elo_probs, outcomes),
            "rps": compute_rps_1x2(elo_probs, outcomes),
            "accuracy": round(elo_acc * 100.0, 1),
        },
        "leaguePriorBaseline": {
            "brierScore": compute_brier_1x2(base_probs, outcomes),
            "logLoss": compute_log_loss_1x2(base_probs, outcomes),
            "rps": compute_rps_1x2(base_probs, outcomes),
        },
        "calibration": build_reliability_bins(binary_home_probs, binary_home_y),
    }
