"""Cycle 25 filter helper tests (pure functions, synthetic data)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantedge.research.filters import (
    expected_value,
    market_breadth,
    passes_ev_filter,
    passes_margin_filter,
    trailing_median_turnover,
)


def test_expected_value_and_ev_filter():
    # Breakeven precision for TP5/SL3 gross is 37.5%; net of 50bps RT cost
    # it rises to 50%: p=0.40 -> gross +0.2% but net -0.3% (cycle 15 math).
    assert expected_value(0.40, 0.60) == pytest.approx(0.002)
    assert passes_ev_filter(0.40, 0.60) is False
    assert passes_ev_filter(0.60, 0.40) is True
    # Timeout-heavy row: low p_tp and low p_sl -> EV dominated by costs.
    assert passes_ev_filter(0.20, 0.20) is False


def test_margin_filter():
    assert passes_margin_filter([0.6, 0.3, 0.1], 0.25) is True
    assert passes_margin_filter([0.4, 0.35, 0.25], 0.25) is False
    assert passes_margin_filter([0.9], 0.25) is True


def test_trailing_median_turnover_is_causal():
    close = pd.Series([10.0] * 30)
    volume = pd.Series([100.0] * 19 + [100_000.0] + [100.0] * 10)
    out = trailing_median_turnover(close, volume, window=20)
    # At the spike bar the trailing median (incl. current bar) is still 1000:
    # a single extreme print in a 20-bar window cannot move the median.
    assert out.iloc[19] == pytest.approx(1000.0)
    assert np.isnan(out.iloc[18])  # warmup before 20 bars


def test_market_breadth_pit_membership():
    ts1 = pd.Timestamp("2026-01-05 03:45", tz="UTC")
    ts2 = pd.Timestamp("2026-01-06 03:45", tz="UTC")
    panel = pd.DataFrame(
        [
            {"timestamp": ts1, "symbol": "AAA", "adj_close": 110.0, "sma_50": 100.0},
            {"timestamp": ts1, "symbol": "BBB", "adj_close": 90.0, "sma_50": 100.0},
            {"timestamp": ts1, "symbol": "CCC", "adj_close": 200.0, "sma_50": 100.0},
            {"timestamp": ts2, "symbol": "AAA", "adj_close": 110.0, "sma_50": 100.0},
            {"timestamp": ts2, "symbol": "BBB", "adj_close": 120.0, "sma_50": 100.0},
            {"timestamp": ts2, "symbol": "CCC", "adj_close": 200.0, "sma_50": 100.0},
        ]
    )
    from datetime import date

    index = {
        "AAA": [(date(2020, 1, 1), None)],
        "BBB": [(date(2020, 1, 1), None)],
        # CCC is not a member on either date -> excluded from denominator
    }
    breadth = market_breadth(panel, index)
    assert breadth.loc[ts1] == pytest.approx(0.5)
    assert breadth.loc[ts2] == pytest.approx(1.0)
