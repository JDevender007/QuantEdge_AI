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
    simulate_overlapping_tranches,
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


def test_overlapping_tranches_compound_without_costs():
    dates = [pd.Timestamp(f"2024-0{i}-28", tz="UTC") for i in (1, 2, 3)]
    prices = pd.DataFrame(
        {"A": [100.0, 110.0, 121.0]}, index=dates
    )
    selections = {d: ["A"] for d in dates}
    equity = simulate_overlapping_tranches(
        dates, prices, selections, holding=1, capital=1000.0
    )
    assert equity["equity"].tolist() == pytest.approx([1000.0, 1100.0, 1210.0])
    assert equity["costs"].sum() == 0.0


def test_overlapping_tranches_deduct_costs():
    dates = [pd.Timestamp(f"2024-0{i}-28", tz="UTC") for i in (1, 2)]
    prices = pd.DataFrame({"A": [100.0, 110.0]}, index=dates)
    selections = {d: ["A"] for d in dates}
    cost_fn = lambda notional, side, price: 0.01 * notional  # noqa: E731
    equity = simulate_overlapping_tranches(
        dates, prices, selections, holding=1, capital=1000.0, cost_fn=cost_fn
    )
    # day 0: buy 1000 -> cost 10 -> invested 990, equity 990
    assert equity["equity"].iloc[0] == pytest.approx(990.0)
    # day 1: value 990*1.1 = 1089; sell 1089 (cost 10.89); buy 1089 (cost 10.89)
    assert equity["costs"].sum() == pytest.approx(10 + 10.89 + 10.89)
    assert equity["equity"].iloc[1] == pytest.approx(1089 - 10.89 - 10.89)
