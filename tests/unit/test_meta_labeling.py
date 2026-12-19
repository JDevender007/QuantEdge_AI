"""Cycle 26 / P5: meta-labeling utilities on synthetic data."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantedge.research.meta_labeling import (
    cluster_bootstrap_ci,
    max_drawdown_pct,
    meta_labels,
    net_returns,
    per_date_sharpe,
    purged_date_folds,
    select_threshold,
    threshold_scan,
)


def test_purged_folds_respect_embargo_and_partition():
    dates = pd.date_range("2020-01-01", periods=400, freq="D", tz="UTC")
    folds = purged_date_folds(dates, n_splits=4, embargo_days=35)
    # the first slice has no prior history, so it is skipped by design
    assert len(folds) == 3
    seen = []
    for train_idx, test_idx in folds:
        train_dates = dates[train_idx]
        test_dates = dates[test_idx]
        assert train_dates.max() < test_dates.min() - pd.Timedelta(days=35)
        assert not set(train_dates) & set(test_dates)
        seen.extend(test_idx.tolist())
    assert sorted(seen) == list(range(100, 400))


def test_meta_labels_side_and_cost():
    side = pd.Series([1, 1, -1, -1, 0])
    fwd = pd.Series([0.005, 0.002, -0.005, 0.004, 0.01])
    labels = meta_labels(side, fwd, cost=0.0038)
    assert labels.tolist() == [1, 0, 1, 0, 0]
    net = net_returns(side, fwd, cost=0.0038)
    assert net.iloc[0] == pytest.approx(0.0012)
    assert net.iloc[4] == pytest.approx(-0.0038)


def test_threshold_scan_and_selection():
    net = pd.Series([0.01] * 50 + [-0.01] * 50 + [0.0] * 50)
    proba = pd.Series([0.9] * 50 + [0.1] * 100)
    scan = threshold_scan(proba, net, [0.1, 0.5, 0.95], min_trades=100)
    row05 = scan[scan["threshold"] == 0.5].iloc[0]
    assert row05["retained"] == 50
    assert row05["mean_net_bps_retained"] == pytest.approx(100.0)
    assert scan[scan["threshold"] == 0.95].iloc[0]["retained"] == 0
    # 0.5 has the best mean and is eligible (>=100 rows at 0.1; at 0.5 only 50
    # rows so it must be ineligible -> selection falls back to 0.1)
    assert select_threshold(scan) == pytest.approx(0.1)
    scan2 = threshold_scan(proba, net, [0.5], min_trades=10)
    assert select_threshold(scan2) == pytest.approx(0.5)


def test_drawdown_and_sharpe():
    net = pd.Series([0.1, -0.2, 0.05])
    assert max_drawdown_pct(net) == pytest.approx((0.9 - 1.1) / 1.1 * 100)
    dates = pd.Series(pd.date_range("2024-01-01", periods=3, freq="D", tz="UTC"))
    expected = net.mean() / net.std() * np.sqrt(252)
    assert per_date_sharpe(net, dates) == pytest.approx(expected)
    assert np.isnan(
        per_date_sharpe(
            pd.Series([0.01] * 5),
            pd.Series(pd.date_range("2024-01-01", periods=5, freq="D", tz="UTC")),
        )
    )


def test_cluster_bootstrap_ci():
    rng = np.random.default_rng(0)
    values = rng.normal(0.001, 0.01, 300)
    clusters = np.repeat(np.arange(60), 5)
    out = cluster_bootstrap_ci(values, clusters)
    assert out["lo"] < out["point"] < out["hi"]
    assert out["n_clusters"] == 60
    assert out["n_values"] == 300
