"""2.0 P4: liquidity features (causality) and the liquidity-aware sizing cap."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from quantedge.research.liquidity_features import (
    LIQUIDITY_FEATURE_COLUMNS,
    liquidity_for_symbol,
)
from quantedge.risk.position_sizing import compute_position_size


def _frame(n: int = 120) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    return pd.DataFrame(
        {
            "timestamp": [datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=i) for i in range(n)],
            "close": close,
            "vwap_session": close * (1 + rng.normal(0, 0.002, n)),
            "turnover_proxy": close * rng.uniform(50_000, 500_000, n),
            "log_ret_1": np.r_[np.nan, np.diff(np.log(close))],
        }
    )


def test_liquidity_columns_and_vwap_deviation():
    frame = _frame()
    out = liquidity_for_symbol(frame)
    assert list(out.columns) == LIQUIDITY_FEATURE_COLUMNS
    expected = frame["close"] / frame["vwap_session"] - 1
    pd.testing.assert_series_equal(
        out["liq_vwap_dev"], expected.rename("liq_vwap_dev"), check_exact=False
    )
    assert out["liq_amihud_20"].dropna().ge(0).all()


def test_liquidity_features_are_causal_under_truncation():
    frame = _frame()
    full = liquidity_for_symbol(frame)
    short = liquidity_for_symbol(frame.iloc[:60].reset_index(drop=True))
    for column in LIQUIDITY_FEATURE_COLUMNS:
        pd.testing.assert_series_equal(
            short[column], full[column].iloc[:60], check_names=False, check_exact=False
        )


def _size(**kwargs):
    base = dict(
        equity_inr=1_000_000,
        cash_inr=1_000_000,
        entry_price=100.0,
        stop_price=95.0,
        risk_fraction=0.01,
        max_risk_fraction=0.02,
    )
    base.update(kwargs)
    return compute_position_size(**base)


def test_sizing_default_has_no_liquidity_factor():
    sizing = _size()
    assert "liquidity" not in sizing.all_factors
    assert sizing.quantity > 0


def test_sizing_liquidity_cap_binds():
    # 5% of 1,000 shares = 50 shares, far below the risk/cash allowance.
    sizing = _size(max_bar_volume=1_000)
    assert sizing.all_factors["liquidity"] == 50
    assert sizing.quantity == 50
    assert sizing.limiting_factor == "liquidity"


def test_sizing_liquidity_zero_volume_blocks():
    sizing = _size(max_bar_volume=0)
    assert sizing.quantity == 0
    assert sizing.limiting_factor == "liquidity"


def test_sizing_large_volume_does_not_bind():
    sizing = _size(max_bar_volume=10_000_000)
    assert sizing.quantity == min(sizing.all_factors.values())
    assert sizing.limiting_factor != "liquidity"
