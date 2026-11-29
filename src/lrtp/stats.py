"""Binomial confidence bounds for the N-run statistical gate.

Used when a backend is non-deterministic (a real model, or the seeded noisy
mock). The default PR path still uses a single deterministic scripted-mock run
and the exact regression gate. This module is standard-library only.

The one-sided Clopper-Pearson upper bound is the default. Wilson's score
interval is also provided. Neither claims to be a real-model measurement; they
are statistical summaries of the recorded trial outcomes.
"""

from __future__ import annotations

import math

# Standard-normal quantiles for the usual confidence levels.
# onesided=True -> z_{alpha}; onesided=False -> z_{alpha/2}.
_Z = {
    (0.90, True): 1.2815515655446004,
    (0.95, True): 1.6448536269514722,
    (0.99, True): 2.3263478740408408,
    (0.90, False): 1.6448536269514722,
    (0.95, False): 1.959963984540054,
    (0.99, False): 2.5758293035489004,
}


class StatsError(ValueError):
    """Raised when a bound cannot be computed from the given inputs."""


def z_score(confidence: float, onesided: bool = True) -> float:
    """Return the standard-normal quantile for ``confidence``."""
    key = (round(confidence, 4), onesided)
    if key in _Z:
        return _Z[key]
    # Acklam's rational approximation of the inverse normal CDF (for other levels).
    alpha = 1.0 - confidence if onesided else (1.0 - confidence) / 2.0
    return _inv_norm_upper(1.0 - alpha)


def _inv_norm_upper(p: float) -> float:
    if not 0.0 < p < 1.0:
        raise StatsError(f"probability {p} is out of (0, 1)")
    # Coefficients from Acklam's approximation.
    a = (-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
         1.383577459334128e02, -3.066479806614736e01, 2.506628277459239e00)
    b = (-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
         6.680131188771972e01, -1.328068155288572e01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
         -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00,
         3.754408661907416e00)
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
        )
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
        )
    q = p - 0.5
    r = q * q
    return ((((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q) / (
        ((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1
    )


def binomial_pmf(k: int, n: int, p: float) -> float:
    if n < 0 or k < 0 or k > n:
        return 0.0
    if p <= 0.0:
        return 1.0 if k == 0 else 0.0
    if p >= 1.0:
        return 1.0 if k == n else 0.0
    # Log-space for numerical stability on larger n.
    logp = math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
    logp += k * math.log(p) + (n - k) * math.log(1.0 - p)
    return math.exp(logp)


def binomial_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return sum(binomial_pmf(i, n, p) for i in range(k + 1))


def clopper_pearson_upper(
    k: int, n: int, confidence: float = 0.95, *, onesided: bool = True
) -> float:
    """One-sided (default) or two-sided Clopper-Pearson upper bound on a proportion.

    ``k`` successes in ``n`` independent trials. When ``k == 0`` the closed form
    ``1 - alpha ** (1/n)`` is used. When ``k == n`` the bound is 1.
    """
    _check_kn(k, n, confidence)
    if k >= n:
        return 1.0
    alpha = 1.0 - confidence
    target = alpha if onesided else alpha / 2.0
    if k == 0:
        return 1.0 - target ** (1.0 / n)
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if binomial_cdf(k, n, mid) > target:
            lo = mid
        else:
            hi = mid
    return hi


def wilson_upper(
    k: int, n: int, confidence: float = 0.95, *, onesided: bool = True
) -> float:
    """Wilson score upper bound on a binomial proportion."""
    _check_kn(k, n, confidence)
    z = z_score(confidence, onesided)
    phat = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = (phat + z2 / (2.0 * n)) / denom
    margin = z * math.sqrt((phat * (1.0 - phat) + z2 / (4.0 * n)) / n) / denom
    return min(1.0, max(0.0, centre + margin))


def upper_bound(
    k: int,
    n: int,
    confidence: float = 0.95,
    *,
    method: str = "clopper-pearson",
    onesided: bool = True,
) -> float:
    """Dispatch to Clopper-Pearson or Wilson. ``method`` is case-insensitive."""
    name = method.strip().lower().replace("_", "-")
    if name in {"clopper-pearson", "clopper", "cp"}:
        return clopper_pearson_upper(k, n, confidence, onesided=onesided)
    if name in {"wilson", "wilson-score"}:
        return wilson_upper(k, n, confidence, onesided=onesided)
    raise StatsError(f"unknown bound method '{method}'")


def _check_kn(k: int, n: int, confidence: float) -> None:
    if n <= 0:
        raise StatsError("n must be a positive number of trials")
    if k < 0 or k > n:
        raise StatsError(f"k={k} is not in [0, {n}]")
    if not 0.0 < confidence < 1.0:
        raise StatsError(f"confidence {confidence} is not in (0, 1)")
