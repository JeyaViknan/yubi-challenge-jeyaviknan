"""Small, dependency-free interval estimates for proportions."""

from __future__ import annotations

import math

Z_95 = 1.959963984540054  # two-sided 95% normal quantile


def wilson_interval(successes: int, n: int, z: float = Z_95) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion; (0, 1) when n is 0.

    Preferred over the normal approximation because it stays inside [0, 1] and behaves
    well for small n and proportions near 0 or 1, which is where per-rule metrics live.
    """
    if n == 0:
        return 0.0, 1.0
    if not 0 <= successes <= n:
        raise ValueError("successes must be between 0 and n")
    p = successes / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    low = 0.0 if successes == 0 else max(0.0, centre - half)
    high = 1.0 if successes == n else min(1.0, centre + half)
    return low, high


def binomial_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p), summed in log space so large n is safe."""
    if k < 0:
        return 0.0
    if k >= n or p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    log_p, log_q = math.log(p), math.log1p(-p)
    total = 0.0
    for i in range(k + 1):
        log_term = (
            math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
            + i * log_p + (n - i) * log_q
        )  # fmt: skip
        total += math.exp(log_term)
    return min(1.0, total)


def clopper_pearson_upper(k: int, n: int, confidence: float = 0.95) -> float:
    """One-sided exact upper bound on a binomial rate after k events in n trials.

    It is the rate u at which seeing k or fewer events has probability 1 - confidence:
    P(X <= k | n, u) = 1 - confidence. Found by bisection (the CDF falls as u rises).
    With k = 0 it equals 1 - (1 - confidence)^(1/n), about 3/n at 95% (rule of three).
    """
    if n <= 0:
        return 1.0
    if not 0 <= k <= n:
        raise ValueError("k must be between 0 and n")
    if k == n:
        return 1.0
    tail = 1.0 - confidence
    low, high = k / n, 1.0
    for _ in range(100):
        middle = (low + high) / 2
        if binomial_cdf(k, n, middle) > tail:
            low = middle
        else:
            high = middle
    return high


def two_proportion_z(x0: int, n0: int, x1: int, n1: int) -> float:
    """z statistic for "rate 1 is higher than rate 0", with the pooled standard error.
    Positive when group 1 has the higher rate; 0 when either group is empty or the pooled
    rate is 0 or 1."""
    if n0 == 0 or n1 == 0:
        return 0.0
    pooled = (x0 + x1) / (n0 + n1)
    if pooled in (0.0, 1.0):
        return 0.0
    error = math.sqrt(pooled * (1 - pooled) * (1 / n0 + 1 / n1))
    return (x1 / n1 - x0 / n0) / error
