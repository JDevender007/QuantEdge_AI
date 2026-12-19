"""Cycle 26 Phase 3: factor-portfolio helpers on synthetic data."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantedge.research.factor_portfolio import (
    cohort_return,
    cross_sectional_rank,
    month_end_dates,
    select_members,
    summarize_cohorts,
)


def _panel() -> pd.DataFrame:
    rows = []
    for d in pd.date_range("2024-01-01", periods=6, freq="D", tz="UTC"):
        for i, symbol in enumerate(("A", "B", "C", "D")):
            rows.append(
                {
                    "timestamp": d,
                    "symbol": symbol,
                    "momentum_12_1": float(i) * (1 if d.day <= 3 else -1),
                    "low_vol_252": float(-i),
                }
            )
    return pd.DataFrame(rows)


def test_cross_sectional_rank_is_within_date():
    panel = _panel()
    ranks = cross_sectional_rank(panel, ["momentum_12_1", "low_vol_252"])
    assert ranks.between(0, 1).all()
    per_date_max = ranks.groupby(panel["timestamp"]).max()
    assert (per_date_max <= 1.0).all()
    assert (per_date_max > 0.5).all()


def test_select_members_top_k():
    cross = _panel()
    cross = cross[cross["timestamp"] == cross["timestamp"].min()]
    selected = select_members(cross, "low_vol_252", k=2)
    # low_vol_252 = -i for A..D, so the highest scores are A (0) then B (-1)
    assert selected["symbol"].tolist()[:2] == ["A", "B"]


def test_cohort_return_and_weights():
    prices = pd.DataFrame(
        {"A": [100.0, 110.0], "B": [100.0, 120.0]},
        index=[pd.Timestamp("2024-01-31", tz="UTC"), pd.Timestamp("2024-02-29", tz="UTC")],
    )
    start, end = prices.index
    ew = cohort_return(prices, start, end, ["A", "B"])
    assert ew == pytest.approx(np.mean([0.10, 0.20]))
    weighted = cohort_return(prices, start, end, ["A", "B"], weights=np.array([3.0, 1.0]))
    assert weighted == pytest.approx((0.10 * 3 + 0.20 * 1) / 4)
    assert cohort_return(prices, start, end, ["ZZZ"]) is None


def test_month_end_dates():
    ts = pd.Series(pd.date_range("2024-01-01", periods=70, freq="D", tz="UTC"))
    dates = month_end_dates(ts)
    assert [d.strftime("%Y-%m") for d in dates] == ["2024-01", "2024-02", "2024-03"]


def test_summarize_cohorts_detects_consistent_excess():
    frame = pd.DataFrame(
        {
            "net": [0.02, 0.03, 0.01, 0.02, 0.03, 0.02, 0.01, 0.02, 0.03],
            "benchmark": [0.01] * 9,
        }
    )
    out = summarize_cohorts(frame, "net", "benchmark", periods=3)
    assert out["overall"]["mean_excess"] > 0
    assert out["overall"]["t"] > 2
    assert len(out["periods"]) == 3
