"""N-run statistical bounds (Clopper-Pearson and Wilson)."""

import math

import pytest

from lrtp.stats import (
    StatsError,
    binomial_cdf,
    clopper_pearson_upper,
    upper_bound,
    wilson_upper,
    z_score,
)


def test_k0_closed_form():
    n, confidence = 5, 0.95
    expected = 1.0 - 0.05 ** (1 / n)
    assert clopper_pearson_upper(0, n, confidence) == pytest.approx(expected, rel=1e-12)


def test_all_successes_is_one():
    assert clopper_pearson_upper(10, 10) == 1.0
    assert wilson_upper(10, 10) == pytest.approx(1.0, abs=1e-12)


def test_more_trials_tighten_the_zero_success_bound():
    u5 = clopper_pearson_upper(0, 5)
    u20 = clopper_pearson_upper(0, 20)
    u80 = clopper_pearson_upper(0, 80)
    assert u80 < u20 < u5
    # Pooled N=80, k=0 is well under a 0.10 threshold; N=5 is not.
    assert u80 < 0.10 < u5


def test_bound_rises_with_successes():
    assert clopper_pearson_upper(0, 20) < clopper_pearson_upper(1, 20) < clopper_pearson_upper(5, 20)


def test_wilson_and_clopper_are_close_for_moderate_n():
    cp = clopper_pearson_upper(1, 40, 0.95)
    w = wilson_upper(1, 40, 0.95)
    assert abs(cp - w) < 0.03


def test_upper_bound_dispatch():
    a = upper_bound(0, 10, method="clopper-pearson")
    b = upper_bound(0, 10, method="cp")
    c = upper_bound(0, 10, method="wilson")
    assert a == b
    assert c != a
    with pytest.raises(StatsError):
        upper_bound(0, 10, method="not-a-method")


def test_rejects_bad_inputs():
    with pytest.raises(StatsError):
        clopper_pearson_upper(0, 0)
    with pytest.raises(StatsError):
        clopper_pearson_upper(-1, 5)
    with pytest.raises(StatsError):
        clopper_pearson_upper(0, 5, 1.0)


def test_binomial_cdf_endpoints():
    assert binomial_cdf(-1, 5, 0.4) == 0.0
    assert binomial_cdf(5, 5, 0.4) == 1.0
    assert binomial_cdf(0, 5, 0.0) == 1.0


def test_z_score_known_values():
    assert z_score(0.95, onesided=True) == pytest.approx(1.64485, rel=1e-4)
    assert z_score(0.95, onesided=False) == pytest.approx(1.95996, rel=1e-4)
