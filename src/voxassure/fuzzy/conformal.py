"""Split-conformal thresholds for the cascade.

tau_lo (miss control): with n calibration positives sorted ascending, take the k-th
smallest score, k = floor(alpha * (n + 1)). For a new violating turn exchangeable with the
calibration positives, P(score < tau_lo) <= k / (n + 1) <= alpha. Turns below tau_lo are
cleared without review, so alpha bounds the share of violations cleared that way.

tau_hi (false-alarm control): with m calibration negatives, take the j-th smallest score,
j = ceil((1 - beta) * (m + 1)); P(a new clean turn scores >= tau_hi) <= beta. Turns at or
above tau_hi are violations without review.

The guarantee holds only under exchangeability (same distribution as calibration). New
phrasings break it; held-out families, canaries and drift alarms measure how much.
"""

from __future__ import annotations

import math


def lower_threshold(positive_scores: list[float], alpha: float) -> float:
    if not 0 < alpha < 1:
        raise ValueError("alpha must be in (0, 1)")
    ordered = sorted(positive_scores)
    k = math.floor(alpha * (len(ordered) + 1))
    if k < 1:
        return 0.0  # too few positives to clear anything: everything is reviewed
    return ordered[k - 1]


def upper_threshold(negative_scores: list[float], beta: float) -> float:
    if not 0 < beta < 1:
        raise ValueError("beta must be in (0, 1)")
    ordered = sorted(negative_scores)
    j = math.ceil((1 - beta) * (len(ordered) + 1))
    if j > len(ordered):
        return math.inf  # too few negatives to trust any score: nothing auto-fails
    return math.nextafter(ordered[j - 1], math.inf)
