"""Cycle 27 Phase 1: allocation methods and the delta-rebalanced simulator."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantedge.research.portfolio_allocation import (
    hrp_weights,
    inverse_vol_weights,
    min_variance_weights,
    risk_parity_weights,
    shrink_cov,
    simulate_rebalanced_portfolio,
    weights_from_cov,
)


def _cov(n: int = 6, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    loadings = rng.normal(size=(n, 2))
    cov = loadings @ loadings.T + np.diag(rng.uniform(0.5, 1.5, n))
    names = [f"S{i}" for i in range(n)]
    return pd.DataFrame(cov, index=names, columns=names)


@pytest.mark.parametrize(
    "method", ["invvol", "risk_parity", "min_variance", "min_variance_shrunk", "hrp"]
)
def test_weights_are_long_only_and_sum_to_one(method: str):
    w = weights_from_cov(_cov(), method)
    assert w.sum() == pytest.approx(1.0)
    assert (w >= 0).all()


def test_min_variance_beats_equal_weight():
    cov = _cov()
    n = len(cov)
    w_mv = min_variance_weights(cov)
    ew = np.full(n, 1.0 / n)
    assert float(w_mv @ cov @ w_mv) <= float(ew @ cov @ ew) + 1e-12


def test_risk_parity_equalizes_risk_contributions():
    cov = _cov()
    w = risk_parity_weights(cov).to_numpy()
    rc = w * (cov.to_numpy() @ w)
    assert rc.std() / rc.mean() < 0.01


def test_hrp_and_invvol_shapes():
    cov = _cov()
    assert hrp_weights(cov).index.tolist() == cov.index.tolist()
    inv = inverse_vol_weights(cov)
    assert inv.idxmax() == cov.index[np.argmin(np.diag(cov))]


def test_shrink_cov_is_symmetric_psd():
    rng = np.random.default_rng(1)
    returns = pd.DataFrame(rng.normal(size=(200, 5)) * 0.01, columns=list("ABCDE"))
    cov = shrink_cov(returns)
    assert cov.shape == (5, 5)
    assert np.allclose(cov, cov.T)
    assert np.linalg.eigvalsh(cov.to_numpy()).min() >= -1e-10


def test_simulator_tracks_weights_without_cost():
    dates = [pd.Timestamp(f"2024-0{i}-28", tz="UTC") for i in (1, 2, 3)]
    prices = pd.DataFrame({"A": [100.0, 100.0, 100.0], "B": [50.0, 50.0, 50.0]}, index=dates)
    weights = {"A": 0.5, "B": 0.5}
    out = simulate_rebalanced_portfolio(
        dates, prices, lambda d, v: weights, capital=1000.0
    )
    assert out["equity"].tolist() == pytest.approx([1000.0, 1000.0, 1000.0])
    assert out["traded"].tolist() == pytest.approx([1000.0, 0.0, 0.0])  # delta only


def test_simulator_ignores_non_finite_weights():
    dates = [pd.Timestamp("2024-01-28", tz="UTC")]
    prices = pd.DataFrame({"A": [100.0]}, index=dates)
    weights = {"A": float("nan")}
    out = simulate_rebalanced_portfolio(dates, prices, lambda d, v: weights, capital=1000.0)
    assert out["equity"].iloc[0] == pytest.approx(1000.0)  # nothing traded
    assert out["traded"].iloc[0] == 0.0


def test_simulator_compounds_and_charges_costs():
    dates = [pd.Timestamp(f"2024-0{i}-28", tz="UTC") for i in (1, 2)]
    prices = pd.DataFrame({"A": [100.0, 110.0]}, index=dates)
    cost_fn = lambda notional, side, price: 0.01 * notional  # noqa: E731
    out = simulate_rebalanced_portfolio(
        dates, prices, lambda d, v: {"A": 1.0}, capital=1000.0, cost_fn=cost_fn
    )
    assert out["equity"].iloc[0] == pytest.approx(990.0)  # paid 10 to enter
    assert out["equity"].iloc[1] == pytest.approx(1089.0)  # 990 * 1.1
    assert out["costs"].sum() > 0
