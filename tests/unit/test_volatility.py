"""Cycle 27 Phase 2: volatility primitives on synthetic series."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantedge.research.volatility import (
    conformal_quantile,
    ewma_variance,
    garch_variance_path,
    hist_variance,
    qlike,
    realized_downside_variance,
    realized_variance,
)

PARAMS = {"omega": 1e-6, "alpha[1]": 0.08, "beta[1]": 0.90, "gamma[1]": 0.05}


def test_realized_variance_is_forward_looking():
    returns = pd.Series([0.01, 0.02, 0.03, 0.04])
    rv = realized_variance(returns, horizon=2)
    assert rv.iloc[0] == pytest.approx(0.02**2 + 0.03**2)
    assert rv.iloc[1] == pytest.approx(0.03**2 + 0.04**2)
    assert np.isnan(rv.iloc[-1])


def test_realized_downside_uses_only_negative_returns():
    returns = pd.Series([0.02, -0.01, 0.03, -0.04])
    rv = realized_downside_variance(returns, horizon=2)
    assert rv.iloc[0] == pytest.approx(0.01**2)  # only the negative one counts
    assert rv.iloc[1] == pytest.approx(0.04**2)


def test_qlike_perfect_and_scale():
    actual = np.array([1e-4, 4e-4])
    assert qlike(actual, actual) == pytest.approx(np.mean(np.log(actual) + 1))
    # QLIKE penalizes under-forecast more than over-forecast
    under = qlike(actual, actual * 0.5)
    over = qlike(actual, actual * 2.0)
    assert under > over
    assert np.isnan(qlike(actual, np.array([np.nan, 0.0])))


def test_garch_path_is_causal_under_truncation():
    rng = np.random.default_rng(2)
    returns = rng.normal(0, 0.01, 200)
    full = garch_variance_path(returns, PARAMS, "garch", start_index=50)
    for kind in ("egarch", "gjr"):
        full_k = garch_variance_path(returns, PARAMS, kind, start_index=50)
        short_k = garch_variance_path(returns[:120], PARAMS, kind, start_index=50)
        np.testing.assert_allclose(short_k[50:120], full_k[50:120], rtol=1e-10)
    short = garch_variance_path(returns[:120], PARAMS, "garch", start_index=50)
    np.testing.assert_allclose(short[50:120], full[50:120], rtol=1e-10)
    assert np.isnan(full[:50]).all()
    assert (full[50:] > 0).all()


def test_baselines_positive_and_causal():
    rng = np.random.default_rng(3)
    returns = pd.Series(rng.normal(0, 0.01, 100))
    hv = hist_variance(returns, window=20, horizon=5)
    ew = ewma_variance(returns, horizon=5)
    assert (hv.dropna() > 0).all()
    assert (ew.dropna() > 0).all()
    # truncation: values up to row 60 must not change with future data
    hv_short = hist_variance(returns.iloc[:60], window=20, horizon=5)
    pd.testing.assert_series_equal(
        hv.iloc[:60], hv_short, check_names=False, check_exact=False
    )


def test_conformal_quantile():
    residuals = np.arange(1, 101, dtype=float)  # 1..100
    q = conformal_quantile(residuals, alpha=0.1)
    assert q == pytest.approx(91.0)  # ceil(101*0.9)=91st smallest
    assert np.isnan(conformal_quantile(np.array([])))
