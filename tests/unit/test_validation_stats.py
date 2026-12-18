"""2.0 P9: block bootstrap, Deflated Sharpe and PBO on synthetic data."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from quantedge.research.validation_stats import (
    block_bootstrap_ci,
    deflated_sharpe_ratio,
    probability_of_backtest_overfitting,
    profit_factor,
    sharpe_ratio,
)


def test_block_bootstrap_ci_brackets_mean():
    rng = np.random.default_rng(3)
    series = rng.normal(1.0, 1.0, 500)
    out = block_bootstrap_ci(series, block=5)
    assert out["lo"] < out["point"] < out["hi"]
    assert abs(out["point"] - 1.0) < 0.2


def test_block_bootstrap_widens_with_autocorrelation():
    rng = np.random.default_rng(4)
    n = 1000
    noise = rng.normal(0, 1, n)
    series = np.empty(n)
    series[0] = noise[0]
    for i in range(1, n):  # AR(1), rho = 0.8
        series[i] = 0.8 * series[i - 1] + noise[i]
    iid = block_bootstrap_ci(series, block=1, n_boot=1000)
    blocked = block_bootstrap_ci(series, block=20, n_boot=1000)
    width_iid = iid["hi"] - iid["lo"]
    width_blocked = blocked["hi"] - blocked["lo"]
    assert width_blocked > 1.5 * width_iid


def test_sharpe_and_profit_factor_edges():
    assert math.isnan(sharpe_ratio([0.01] * 50))
    assert profit_factor([-0.01, -0.02]) == 0.0
    assert profit_factor([0.02, -0.01, 0.02]) == pytest.approx(4.0)


def test_deflated_sharpe_decreases_with_trials():
    rng = np.random.default_rng(5)
    modest = rng.normal(0.0008, 0.01, 500)
    dsr_1 = deflated_sharpe_ratio(modest, n_trials=1)["dsr"]
    dsr_10 = deflated_sharpe_ratio(modest, n_trials=10)["dsr"]
    dsr_1000 = deflated_sharpe_ratio(modest, n_trials=1000)["dsr"]
    assert dsr_1 > dsr_10 > dsr_1000
    noise = rng.normal(0.0, 0.01, 500)
    assert deflated_sharpe_ratio(noise, n_trials=100)["dsr"] < 0.5


def test_pbo_low_for_genuine_winner():
    rng = np.random.default_rng(6)
    matrix = pd.DataFrame(rng.normal(0, 0.01, (400, 6)))
    matrix[0] += 0.01  # config 0 has a real edge
    out = probability_of_backtest_overfitting(matrix, n_blocks=10)
    assert out["pbo"] <= 0.1


def test_pbo_near_half_for_pure_noise():
    rng = np.random.default_rng(7)
    matrix = pd.DataFrame(rng.normal(0, 0.01, (400, 6)))
    out = probability_of_backtest_overfitting(matrix, n_blocks=10)
    assert 0.2 <= out["pbo"] <= 0.8


def test_pbo_rejects_degenerate_shape():
    with pytest.raises(ValueError):
        probability_of_backtest_overfitting(pd.DataFrame(np.zeros((100, 1))))
