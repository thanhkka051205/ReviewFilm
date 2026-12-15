"""
PitchMind AI Pro V5.0 — Probability Calibration & Scoring Metrics
Computes Brier Score, Log Loss, Ranked Probability Score (RPS), Accuracy,
and 10-bin Reliability Diagram (0-10% .. 90-100%).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple


def compute_brier_1x2(probs: List[Tuple[float, float, float]], outcomes: List[int]) -> Optional[float]:
    """outcomes: 0=Home, 1=Draw, 2=Away."""
    if not probs:
        return None
    total = 0.0
    for (ph, pd, pa), y in zip(probs, outcomes):
        yh = 1.0 if y == 0 else 0.0
        yd = 1.0 if y == 1 else 0.0
        ya = 1.0 if y == 2 else 0.0
        total += (ph - yh) ** 2 + (pd - yd) ** 2 + (pa - ya) ** 2
    return round(total / len(probs), 4)


def compute_log_loss_1x2(probs: List[Tuple[float, float, float]], outcomes: List[int]) -> Optional[float]:
    if not probs:
        return None
    eps = 1e-6
    total = 0.0
    for (ph, pd, pa), y in zip(probs, outcomes):
        p = max(eps, min(1.0 - eps, (ph, pd, pa)[y]))
        total += -math.log(p)
    return round(total / len(probs), 4)


def compute_rps_1x2(probs: List[Tuple[float, float, float]], outcomes: List[int]) -> Optional[float]:
    """Ranked Probability Score for ordered 1X2 outcomes."""
    if not probs:
        return None
    total = 0.0
    for (ph, pd, _), y in zip(probs, outcomes):
        cdf_p1 = ph
        cdf_p2 = ph + pd
        cdf_y1 = 1.0 if y == 0 else 0.0
        cdf_y2 = 1.0 if y <= 1 else 0.0
        total += 0.5 * ((cdf_p1 - cdf_y1) ** 2 + (cdf_p2 - cdf_y2) ** 2)
    return round(total / len(probs), 4)


def build_reliability_bins(pred_probs: List[float], binary_outcomes: List[int]) -> Dict[str, Any]:
    """Group binary predictions into 10% bins (0-10% .. 90-100%) and compute ECE."""
    bins = [
        {"range": f"{i * 10}-{(i + 1) * 10}%", "count": 0, "avgPred": None, "empiricalFreq": None}
        for i in range(10)
    ]
    sums_p = [0.0] * 10
    sums_y = [0] * 10
    counts = [0] * 10

    for p, y in zip(pred_probs, binary_outcomes):
        idx = min(9, max(0, int(p * 10)))
        counts[idx] += 1
        sums_p[idx] += p
        sums_y[idx] += int(y)

    n = len(pred_probs)
    ece = 0.0
    for i in range(10):
        if counts[i] > 0:
            ap = sums_p[i] / counts[i]
            ef = sums_y[i] / counts[i]
            bins[i]["count"] = counts[i]
            bins[i]["avgPred"] = round(ap * 100.0, 1)
            bins[i]["empiricalFreq"] = round(ef * 100.0, 1)
            ece += (counts[i] / n) * abs(ap - ef)

    return {
        "sampleSize": n,
        "calibrationError": round(ece, 4) if n > 0 else None,
        "bins": bins,
        "note": "Mẫu < 30 chưa đủ để kết luận độ chính xác thống kê."
        if n < 30
        else "Đủ mẫu cơ bản để theo dõi hiệu chỉnh.",
    }
