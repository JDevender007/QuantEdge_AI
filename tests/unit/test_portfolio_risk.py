"""Cycle 27 Phase 3: risk metrics and stress primitives on synthetic data."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantedge.research.portfolio_risk import (
    consecutive_loss_limits,
    equicorrelation_stress,
    gap_stress,
    parametric_var_cvar,
    tail_metrics,
    var_cvar,
    vol_target_returns,
)


def test_var_cvar_ordering_and_scale():
    rng = np.random.default_rng(0)
    returns = rng.normal(0, 0.01, 5000)
    h = var_cvar(returns, 0.95)
    assert 0 < h["var"] < h["cvar"] < 0.1
    p = parametric_var_cvar(returns, 0.95)
    assert p["var"] == pytest.approx(h["var"], rel=0.25)
    assert p["cvar"] == pytest.approx(h["cvar"], rel=0.25)


def test_tail_metrics_descriptive():
    rng = np.random.default_rng(1)
    returns = pd.Series(rng.normal(0.005, 0.04, 200))
    m = tail_metrics(returns)
    assert m["worst_period"] == round(float(returns.min()), 4)
    assert m["max_drawdown"] <= 0
    assert m["cvar99"] >= m["var99"] >= m["var95"] >= 0


def test_vol_target_is_causal_and_capped():
    rng = np.random.default_rng(2)
    returns = pd.Series(rng.normal(0, 0.03, 200))
    out = vol_target_returns(returns, target_annual=1.0, window=12)
    assert out["exposure"].iloc[0] == 0.0  # no history -> no exposure
    assert (out["exposure"] <= 1.0).all()
    low = vol_target_returns(returns, target_annual=0.05, window=12)
    assert (low["exposure"].dropna() < 1.0).any()
    # truncation: exposure up to row k is unchanged with future data
    short = vol_target_returns(returns.iloc[:100], target_annual=0.2, window=12)
    long = vol_target_returns(returns, target_annual=0.2, window=12)
    pd.testing.assert_series_equal(
        short["exposure"], long["exposure"].iloc[:100], check_names=False
    )


def test_equicorrelation_stress_bounds():
    rng = np.random.default_rng(3)
    common = rng.normal(0, 0.01, 400)
    perfect = pd.DataFrame({"A": common, "B": common, "C": common})
    out = equicorrelation_stress(perfect, [1 / 3, 1 / 3, 1 / 3])
    assert out["ratio"] == pytest.approx(1.0, abs=1e-6)
    indep = pd.DataFrame(rng.normal(0, 0.01, (400, 3)), columns=list("ABC"))
    out2 = equicorrelation_stress(indep, [1 / 3, 1 / 3, 1 / 3])
    assert out2["ratio"] > 1.2


def test_consecutive_loss_limits_match_config():
    out = consecutive_loss_limits(
        equity=20_000,
        risk_per_trade=0.0025,
        max_risk_per_trade=0.005,
        max_daily_loss=0.01,
        max_weekly_loss=0.02,
        max_drawdown=0.05,
    )
    assert out["typical_loss_inr"] == 50
    assert out["worst_loss_inr"] == 100
    assert out["losses_to_daily_worst"] == 2     # Rs 200 daily limit
    assert out["losses_to_weekly_worst"] == 4    # Rs 400 weekly limit
    assert out["losses_to_drawdown_worst"] == 10  # Rs 1,000 shutdown


def test_gap_stress():
    out = gap_stress(0.33, shocks=(-0.20,))
    assert out["gap_20pct"]["equity_impact_pct"] == pytest.approx(-6.6)
    assert out["gap_20pct"]["equity_impact_inr_20k"] == pytest.approx(-1320.0)
